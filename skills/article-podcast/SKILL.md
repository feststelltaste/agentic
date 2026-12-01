---
name: article-podcast
description: Turns an article (file, URL or pasted text) into a podcast MP3, similar to NotebookLM Audio Overviews. Writes a natural spoken script (one host by default, two hosts on request) and renders it fully locally with Qwen3-TTS (VoiceDesign plus Base voice clone, German by default, GPU). Use for "podcast from an article", "article as audio", "make a podcast out of this", "audio overview", "NotebookLM style".
---

# Article to podcast

Two steps: **write the script** (you, the biggest quality lever) and **render it locally** (`scripts/synthesize.py`). Nothing is sent to external services. Findings from the listening tests (voices, tempo, what failed) are in `references/configuration-and-findings.md`. Read it before changing voices or parameters.

## 1. Read the source
Read the file (for a PDF, read the pages you need), the URL, or the text from the prompt. For the **full text of a URL** do not use a fetch tool that only returns summaries (it may quote only briefly from third-party pages). Use `curl -sL -A "Mozilla/5.0" <url>` and cut the HTML down to the `<article>` block with Python (details in the findings document). For third-party articles write your own conversation, do not reproduce the wording.

## 2. Settle the settings
Read the request first. Do not ask again for anything it already states (e.g. "short", "two hosts", "interview"). If something important is missing, ask **one single question**, at most these two points, otherwise use the defaults. The mode is **never** asked: if the request says nothing, it is one host.

| Setting | Default | Alternatives |
|---|---|---|
| Length | 6 minutes (about 1000 words) | 3, 10, 15 |
| Tone | relaxed but factual | factual, humorous |

**Two modes**
- **One host (default):** one speaker, Ben (man), tells and explains the article directly to the listener. Applies whenever nothing else is said.
- **Two hosts:** only on explicit request ("two hosts", "as a conversation", "dialogue"). Ben (man) and Anna (woman), roles in `references/writing-the-script.md`. Interview and debate are variants of this, three speakers only on request.

Output language is German, no question asked. Another language only on explicit request (`"language"` in the script, e.g. `"en"`).

## 3. Models and voices
Qwen3-TTS, 12 Hz, 1.7 billion parameters, 4.3 GB each, local on the GPU (bf16), Hugging Face cache. Only the first download needs the network.

| Model | Purpose |
|---|---|
| `Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign` | renders one reference clip per speaker from the voice description |
| `Qwen/Qwen3-TTS-12Hz-1.7B-Base` | clones that voice for every line so each speaker sounds the same |

Each speaker has a `voice_description` under `speakers`. Without one: speaker 1 is a man in his mid forties, warm and calm (the host in one-host mode), speaker 2 a woman with a high, soft soprano, both in accent-free standard German. These are the wordings that scored well in listening tests (in `scripts/synthesize.py`, `DEFAULT_VOICES`, intentionally in German). If the single host should be a woman, copy her description from `DEFAULT_VOICES` into that speaker's `voice_description`. A third speaker must have a `voice_description` of its own (the script stops otherwise). Own descriptions start with "Deutsche(r) Muttersprachler(in), akzentfreies Hochdeutsch, Podcast-Sprecher(in)" and then describe age, pitch and tone. Per-line style instructions have no effect on a clone.

## 4. Write the script
Read `references/writing-the-script.md` and follow it: roles, dramaturgy, anti-patterns (no "Stell dir vor"), speakable text, length table, JSON format. Important: stay faithful to the article, invent nothing, write numbers and abbreviations the way they are spoken. Never use abbreviations in capitals: "künstliche Intelligenz" instead of "KI" or "K I" (Qwen says "K I" as "kay I").

Check before rendering: `python3 <skill folder>/scripts/check_script.py <script.json>` reports word share per host, line lengths, alternation, anti-patterns and capital abbreviations (two hosts), paragraph length (one host). If it reports problems, rewrite the script, do not render.

Write the script JSON into the working folder (a temporary folder or next to the article, never into a repository unasked). Tell the user the outline first (3 to 6 bullet points), not the whole script, unless asked.

## 5. Render
```bash
python3 <skill folder>/scripts/synthesize.py <script.json> [<folder>]
```
Without an output argument the files land next to the script, with timestamp and title in the name, e.g. `2026-12-01_0825_modern-legacy-dank-kuenstlicher-intelligenz.mp3`, plus `….transcript.md` and the folder `….lines/`. Name the script file by the same pattern: `<YYYY-MM-DD_HHMM>_<title-slug>.json` (lowercase, no umlauts, hyphens, at most 50 characters), built from the episode title. Avoid fixed names like `podcast.mp3`. To force a specific file, pass it as second argument (a folder ending in `/` is created if missing). Output is always MP3, other extensions are replaced by `.mp3`.

| Parameter | Default | Meaning |
|---|---|---|
| `--tempo` | 1.2 | speech tempo via ffmpeg, pitch is kept (the voices speak about 0.8x normal) |
| `--pause` | 0.55 | base pause between speaker changes (longer after long lines, shorter before quick reactions) |
| `--temperature` | 0.6 | sampling temperature, lower = more stable |
| `--seed` | 1 | fixed seed, same input gives the same recording |
| `--redo` | none | re-record lines, 1-based, e.g. `--redo 3,7` |

Always applied: silence trimmed at line edges, loudness evened out per line, overall loudness -16 LUFS.

Each line is stored on its own in `<name>.lines/`. Re-record a bad line with `--redo 3,7` without recomputing everything. The cache is per output file, so pass the same output path again when re-recording single lines (the `.mp3` path printed at the end of the first run), otherwise a new timestamp is created and everything is rendered again. Run long jobs in the background, 50 lines take about 3.5 minutes. On the very first run, render a mini script (3 lines) first, it catches missing models or GPU problems cheaply.

**Setup check (once per machine, and whenever a render fails with an import or model error):**
```bash
python3 <skill folder>/scripts/check_setup.py
```
It checks Python (3.10 or newer), the packages (`qwen-tts` pulls in `transformers`, `accelerate`, `einops`, `librosa`, `soundfile`, `sox`, `torchaudio`), `torch` with a working GPU, the programs `ffmpeg` (with `atempo` and `loudnorm`) and `sox`, free disk space, and the two models in the Hugging Face cache. Every missing item is tagged:
- `[pip]` install it yourself with the printed `pip install` command, then tell the user what you installed.
- `[download]` the two models are about 4.3 GB each (8.6 GB). Tell the user the size, then run `check_setup.py --download`. This is the only step that needs the network.
- `[sudo]` (`ffmpeg`, `sox` via `apt`) needs administrator rights. Give the user the exact command, do not try it without their password.
- `[user]` a decision or hardware issue (GPU driver too old, no GPU, disk full). Explain it and ask. Without a GPU rendering is very slow (not measured).

Tested with Python 3.13, `qwen-tts` 0.1.1, `torch` 2.10 with CUDA 13 and a GPU with 16 GB of memory. Importing `qwen_tts` prints a harmless warning if `flash-attn` is not installed.

## 6. Hand over
State the path of the MP3 and the transcript in one sentence, plus duration and compute time. Ask for a listening check: do the voices stay the same throughout? Does pronunciation break on technical terms? Offer: re-record single lines, other tempo, shorter or longer version. Be honest that the user's ears decide. Without ears you can only check duration and file size.

## Limits
- No real overlap of speakers, interjections come one after another with a short pause.
- Pronunciation of technical terms and names varies, write them close to how they sound.
- For very long episodes (over 60 lines) voice stability is untested.
- The voices are dry on purpose: synthetic reverb sounded unnatural in tests, so the skill has no reverb option.
