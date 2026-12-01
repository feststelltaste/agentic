#!/usr/bin/env python3
"""Turn a podcast script (JSON) into an MP3, fully local.

Usage:
  python3 synthesize.py script.json [out.mp3 | folder] [--pause 0.3] [--tempo 1.2]
                        [--temperature 0.6] [--seed 1] [--redo 3,7]

Engine: Qwen3-TTS 1.7B on the local GPU. Each speaker's voice is created from a text description
("voice_description" in the script): VoiceDesign renders one reference clip, the Base model clones it
for every line, so each speaker sounds the same throughout. Output language is explicit (default German).
Output is always MP3.

Script format:
  {"title": "...", "language": "de",
   "speakers": {"A": {"name": "Ben", "voice_description": "optional"}, "B": {"name": "Anna"}},
   "turns": [{"s": "A", "text": "..."}, ...]}
"""
import argparse, gc, hashlib, json, os, random, re, subprocess, sys, tempfile, time
import numpy as np
import soundfile as sf

CACHE = os.path.expanduser("~/.cache/article-podcast")
LANG_NAMES = {"de": "german", "en": "english", "fr": "french", "es": "spanish", "it": "italian",
              "pt": "portuguese", "ja": "japanese", "zh": "chinese", "ko": "korean", "ru": "russian"}
# Default voices. The wording is in German on purpose (it describes a German-speaking voice) and is exactly
# what scored best in listening tests (man = "a-mann", woman = "f3-hoch"). Change with care, re-listen.
DEFAULT_VOICES = [
    "Deutscher Muttersprachler, Mann Mitte vierzig, warme ruhige Stimme, klares Hochdeutsch ohne Akzent, "
    "Podcast-Moderator, freundlich und neugierig.",
    "Deutsche Muttersprachlerin, akzentfreies Hochdeutsch, Podcast-Sprecherin. Weibliche Stimme, hohe Tonlage, "
    "Sopran, sanft und neugierig, klingt eindeutig nach einer Frau, nicht tief, nicht rau. "
    "Lebendige, abwechslungsreiche Betonung mit deutlicher Satzmelodie, nicht monoton, nicht vorlesend.",
]
# The clone copies the delivery of the reference clip, so the reference text is deliberately expressive
# (question, surprise, emphasis, a pause). A flat greeting text made the clones sound monotone.
REF_TEXT = ("Wirklich? Das hätte ich nicht gedacht! Aber wenn ich ehrlich bin, ergibt es Sinn: "
            "Erst fragt man sich, warum, und dann passt plötzlich alles zusammen. Genau darum geht es heute.")


def slug(text, maxlen=50):
    """Title to filename part: lowercase, umlauts transliterated, hyphens, no special characters."""
    t = text.lower()
    for k, v in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(k, v)
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:maxlen].rstrip("-") or "podcast"


def make_out(out, script_path, script):
    """Output path. Without a file name: <folder>/<YYYY-MM-DD_HHMM>_<title-slug>.mp3. Extension is always .mp3."""
    if out and not (os.path.isdir(out) or out.endswith(("/", os.sep))):
        return os.path.splitext(out)[0] + ".mp3"
    folder = out or os.path.dirname(os.path.abspath(script_path))
    os.makedirs(folder, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d_%H%M")
    return os.path.join(folder, f"{stamp}_{slug(script.get('title', 'podcast'))}.mp3")


def trim_silence(w, sr, thresh=0.01, keep=0.08):
    """Remove silence at the start and end of a line, keep 80 ms."""
    idx = np.where(np.abs(w) > thresh)[0]
    if len(idx) == 0:
        return w
    k = int(sr * keep)
    return w[max(idx[0] - k, 0): idx[-1] + k]


def level(w, target_db=-22.0):
    """Even out line loudness (RMS of the speech part) so no line sounds quieter."""
    v = w[np.abs(w) > 0.01]
    if len(v) == 0:
        return w
    g = min(10 ** (target_db / 20) / (np.sqrt(np.mean(v ** 2)) + 1e-9), 4.0)
    w = w * g
    pk = np.max(np.abs(w))
    return (w * (0.95 / pk) if pk > 0.95 else w).astype(np.float32)


def render_lines(script, sp, batch=6, seed=None, temperature=0.6):
    """Two stages so each speaker sounds the same in all lines:
    1. VoiceDesign renders ONE reference clip per speaker from the description (cached).
    2. The Base model clones that voice for every line."""
    import torch
    from qwen_tts import Qwen3TTSModel
    dev = "cuda:0" if torch.cuda.is_available() else "cpu"
    dtype = torch.bfloat16 if dev != "cpu" else torch.float32
    code = script.get("language") or "de"
    if code not in LANG_NAMES:
        sys.exit(f"Unknown language {code!r}. Allowed: {', '.join(LANG_NAMES)}")
    lang = LANG_NAMES[code]
    used = sorted({t["s"] for t in script["turns"]})

    refs = {}
    for k in used:
        h = hashlib.sha1(json.dumps([sp[k]["voice_description"], lang, REF_TEXT, 1]).encode()).hexdigest()[:12]
        refs[k] = f"{CACHE}/refs/{h}.wav"
    missing = [k for k in used if not os.path.exists(refs[k])]
    if missing:
        print(f"  Stage 1: reference voices {missing} (VoiceDesign, language: {lang})", file=sys.stderr)
        os.makedirs(f"{CACHE}/refs", exist_ok=True)
        vd = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign", device_map=dev, dtype=dtype)
        for k in missing:
            torch.manual_seed(1)
            w, sr = vd.generate_voice_design(text=REF_TEXT, instruct=sp[k]["voice_description"], language=lang,
                                             temperature=temperature, subtalker_temperature=temperature)
            sf.write(refs[k], trim_silence(np.asarray(w[0], dtype=np.float32).squeeze(), sr), sr)
        del vd; gc.collect(); torch.cuda.empty_cache()

    print(f"  Stage 2: clone (Base model, language: {lang})", file=sys.stderr)
    base = Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-Base", device_map=dev, dtype=dtype)
    prompts = {k: base.create_voice_clone_prompt(ref_audio=refs[k], ref_text=REF_TEXT)[0] for k in used}
    turns = script["turns"]
    # Batches run as long as their longest line, so group lines of similar length (restore order afterwards)
    order = sorted(range(len(turns)), key=lambda j: len(turns[j]["text"]))
    results, sr = {}, 24000
    for i in range(0, len(order), batch):
        idx = order[i:i + batch]
        chunk = [turns[j] for j in idx]
        if seed is not None:
            torch.manual_seed(seed + i)
        wavs, sr = base.generate_voice_clone(
            text=[t["text"] for t in chunk], language=[lang] * len(chunk),
            voice_clone_prompt=[prompts[t["s"]] for t in chunk],
            temperature=temperature, subtalker_temperature=temperature)
        for j, w in zip(idx, wavs):
            results[j] = np.asarray(w, dtype=np.float32).squeeze()
        print(f"  {min(i + batch, len(order))}/{len(order)} lines", file=sys.stderr)
    if torch.cuda.is_available():
        print(f"  peak GPU memory: {torch.cuda.max_memory_allocated() / 1024 ** 3:.1f} GB (batch {batch})", file=sys.stderr)
    return [results[j] for j in range(len(turns))], sr


def main():
    ap = argparse.ArgumentParser(description="Render a podcast script (JSON) to MP3, fully local (Qwen3-TTS).")
    ap.add_argument("script", help="podcast script as JSON")
    ap.add_argument("out", nargs="?", default=None,
                    help="target file or folder. Default: next to the script, <timestamp>_<title>.mp3")
    ap.add_argument("--pause", type=float, default=0.55,
                    help="base pause in seconds between speaker changes, before the tempo factor (default 0.55)")
    ap.add_argument("--temperature", type=float, default=0.6,
                    help="sampling temperature, lower = more stable (model default 0.9, default here 0.6)")
    ap.add_argument("--seed", type=int, default=1, help="fixed seed, same input gives the same recording")
    ap.add_argument("--batch", type=int, default=6, help="lines rendered at the same time (default 6)")
    ap.add_argument("--redo", default="", help="re-record lines, 1-based, e.g. 3,7 (uses new randomness)")
    ap.add_argument("--tempo", type=float, default=1.2,
                    help="speech tempo via ffmpeg, pitch is kept (default 1.2, the voices speak ~0.8x normal)")
    a = ap.parse_args()

    script = json.load(open(a.script, encoding="utf-8"))
    a.out = make_out(a.out, a.script, script)
    sp = script["speakers"]
    for i, (k, s) in enumerate(sp.items()):
        if "voice_description" not in s:
            if i >= len(DEFAULT_VOICES):
                sys.exit(f"Speaker {k!r} needs its own \"voice_description\": only {len(DEFAULT_VOICES)} default voices exist")
            s["voice_description"] = DEFAULT_VOICES[i]
    for t in script["turns"]:
        if t["s"] not in sp:
            sys.exit(f"Unknown speaker {t['s']!r} in script")

    t0 = time.time()
    base = os.path.splitext(a.out)[0]
    work = base + ".lines"
    os.makedirs(work, exist_ok=True)
    redo = {int(x) for x in a.redo.split(",") if x.strip()}

    def key(i, t):
        raw = json.dumps(["clone-v1", sp[t["s"]]["voice_description"], t["text"], script.get("language"),
                          a.temperature, a.seed], ensure_ascii=False)
        return os.path.join(work, f"{i:03d}-{hashlib.sha1(raw.encode()).hexdigest()[:10]}.wav")

    paths = [key(i, t) for i, t in enumerate(script["turns"], 1)]
    todo = [i for i, pth in enumerate(paths) if i + 1 in redo or not os.path.exists(pth)]
    for f in os.listdir(work):  # remove stale recordings of lines that will be re-recorded
        for i in todo:
            if f.startswith(f"{i + 1:03d}-"):
                os.remove(os.path.join(work, f))
    sr = 24000
    if todo:
        print(f"Recording {len(todo)} of {len(paths)} lines", file=sys.stderr)
        sub = dict(script, turns=[script["turns"][i] for i in todo])
        seed = random.randrange(10 ** 6) if redo else a.seed  # new randomness when re-rolling
        new, sr = render_lines(sub, sp, batch=a.batch, seed=seed, temperature=a.temperature)
        for i, w in zip(todo, new):
            sf.write(paths[i], w, sr)
    wavs = []
    for pth in paths:
        w, sr = sf.read(pth, dtype="float32")
        wavs.append(level(trim_silence(w, sr)))

    # assemble with natural pauses: longer after a long line (let it land), shorter before a quick
    # reaction, a bit shorter when the same speaker continues
    parts, prev, prev_words = [], None, 0
    for t, w in zip(script["turns"], wavs):
        n = len(t["text"].split())
        if prev is not None:
            f = 1.3 if prev_words > 60 else (1.0 if prev_words > 25 else 0.8)
            if len(t["text"]) < 30:
                f *= 0.6
            if t["s"] == prev:
                f *= 0.7
            parts.append(np.zeros(int(sr * a.pause * f), dtype=np.float32))
        parts.append(w)
        prev, prev_words = t["s"], n
    audio = np.concatenate(parts)

    final = base + ".mp3"  # output is always MP3, loudness -16 LUFS (podcast standard)
    with tempfile.TemporaryDirectory() as td:
        raw = os.path.join(td, "raw.wav")
        sf.write(raw, audio, sr)
        filt = ("atempo=%.3f," % a.tempo if abs(a.tempo - 1.0) > 0.001 else "") + "loudnorm=I=-16:TP=-1.5:LRA=11"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-af", filt, "-ar", "44100",
                        "-b:a", "128k", final], check=True)

    with open(base + ".transcript.md", "w", encoding="utf-8") as f:
        f.write(f"# {script.get('title', 'Podcast')}\n\n")
        for t in script["turns"]:
            f.write(f"**{sp[t['s']].get('name', t['s'])}:** {t['text']}\n\n")
    print(f"Done: {final} ({len(audio) / sr / a.tempo / 60:.1f} min audio, {time.time() - t0:.0f} s compute)")


if __name__ == "__main__":
    main()
