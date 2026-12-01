# Configuration and findings

Notes from listening tests during development. They are judgements by ear, not documentation. Treat them as a starting point, change one thing at a time and listen again.

## Reference setup
- Python with `qwen_tts` 0.1.1, `transformers` 4.57, `torch` 2.10, `soundfile`, `numpy`; `ffmpeg` on the path. `flash-attn` is optional: without it the import prints a warning and everything still runs.
- A GPU with 16 GB of memory is enough. Both models together need about 8.6 GB of disk (4.3 GB each) in the Hugging Face cache and are downloaded on the first run: `Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign` and the `Base` model of the same family.
- Rough speed on such a GPU: an episode of about 5 minutes (45 to 50 lines) renders in about 4 to 5 minutes. Three lines take about 20 seconds including model loading. Re-assembling from cached lines takes a few seconds.
- Reference clips are cached in `~/.cache/article-podcast/refs/`. `scripts/check_setup.py` verifies packages, GPU, programs, disk space and models.

## Why two stages (VoiceDesign, then Base clone)
- Generating every line with VoiceDesign from the same description gives a different voice per line, even though the description is identical.
- Fix: generate **one** reference clip per speaker (fixed reference text, fixed seed, cached) and let the Base model clone that voice for all lines. The result sounds like continuous speakers.
- Consequence: per-line style instructions have no effect on a clone. Emphasis has to come from the text (punctuation, short sentences).
- A changed voice description, language or reference text creates a new reference clip (the cache key is a hash over all three).
- The clone copies the delivery of its reference clip. A flat reference text gives flat speech, so the default reference text is expressive (a question, a surprise, an emphasis).

## Writing voice descriptions
The defaults are in `scripts/synthesize.py` (`DEFAULT_VOICES`). They are written in German on purpose, because the episodes are German.
- Start with the language and the role: native speaker, accent-free standard German, podcast host. This keeps the accent neutral.
- Then give age, pitch and tone. If a voice comes out too low, state the pitch and also exclude the opposite ("not deep, not rough").
- For a female voice, a description of a clearly high, soft voice worked; "mid-thirties, clear" came out almost male, and "young, bright, high" was overdone with a slight accent.
- Add "lively, varied intonation, not monotone, not reading aloud" if a voice sounds flat.
- The default male voice speaks at about 0.8 times normal tempo, which the tempo factor below compensates.

## What did not work
- **Fixed voices of the CustomVoice model** (preset names): clear foreign accent in German. Not used.
- **Kokoro and Piper:** no German, or quality too poor.
- **VoiceDesign line by line:** changing voice (see above).
- **Synthetic room reverb** (convolution, several room sizes and levels): sounded unnatural at every level. Not included. Ideas that were not tried: a physically simulated room or stereo panning of two hosts.

## Sampling and post-processing
- Temperature 0.6 and a fixed seed. The model default (0.9) varies strongly between runs, so the same script came out once good and once bad.
- Lines are stored individually (`<name>.lines/`). Re-record a bad line with `--redo 3,7` (1-based); it gets new randomness. The cache belongs to the output file, a different output name records everything again.
- The model speaks slowly: ffmpeg `atempo` 1.2 keeps the pitch (change with `--tempo`). Above about 1.3 it probably sounds artificial (not tested).
- Silence at the start and end of each line is trimmed to 80 ms.
- Loudness is evened out per line (RMS, -22 dB), then the whole file is normalized to -16 LUFS. Without it, single lines were audibly quieter.
- Pauses between lines: 0.55 s as a base, scaled by the length of the previous line (x1.3 after more than 60 words, x1.0 after 25 to 60, x0.8 for shorter), x0.6 before very short reactions, x0.7 when the same speaker continues. Fixed short pauses (0.3 s) sounded rushed. If a pause inside a line still feels rushed, that is the model's own sentence rhythm: add commas or split the line, then re-record it.

## Pronunciation
- **Spell out abbreviations.** The model reads "KI" like an English "K I". Write "künstliche Intelligenz" ("artificial intelligence") and spell out similar runs of capitals. Brand names that are read as one word are fine and can be added to `ALLOWED` in `scripts/check_script.py`.
- Keep English terms to a few per episode. Pronunciation of terms such as "Dashboard" or "Domain-driven Design" is not guaranteed, so listen to the first render.
- Prefer German terms where a common one exists.

## Getting an article from the web
- A summarizing fetch tool may return only a summary of a page. For the full text of a page you are allowed to use, fetch it with `curl -sL -A "Mozilla/5.0" <url>`, cut the HTML down to the `<article>` block with a small Python script (`re`, `html`), strip the tags and read the result from a temporary folder.
- Third-party articles: respect copyright, render for personal use only, do not publish, and do not copy the wording. Write your own conversation.

## Length
- Rule of thumb: words divided by 150 gives minutes of audio without tempo change; at tempo 1.2 it is about a sixth less. A script of about 1000 words gives about 6 minutes, 800 words about 4.5 minutes.
- An article of around 1100 words fits as a dialogue of about 1000 words if examples and quotes are kept.

## Modes and rules
- **One host is the default.** Two hosts only when the request says so; the mode is not asked.
- With two hosts: exactly two speakers, a man (speaker A) and a woman (speaker B), with the default names from `SKILL.md`.
- German, short sentences, no dashes as punctuation, no "Stell dir vor" ("imagine ...") phrases (see `writing-the-script.md`).
- Output is always MP3. File names contain a timestamp and title elements, no fixed names.

## Two hosts: what makes a dialogue work
- A second host who only asks short questions is a prop. In a test, such a host had under a quarter of the words and most lines were under 12 words. The listeners found it annoying.
- Two hosts who each read long blocks about their own topics still "talk past each other". What worked: each line is short (the longest about 45 words), the hosts alternate, address each other by name, react to the previous line and split lists between them. Word share around 50 to 50.
- These rules can be measured. They are described in `writing-the-script.md` and checked by `scripts/check_script.py`.
- The one-host mode has not been evaluated by ear yet.
