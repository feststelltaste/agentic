# Writing a script that sounds like a podcast

The script matters more for quality than the voice. NotebookLM works because of its dialogue, not only its audio models. The default output language is German, so the example phrases below are German on purpose, each with an English gloss in brackets. For English scripts translate the idea, not the words.

## Modes
- **One host (default):** one speaker (`A`, Ben), only `speakers: {"A": ...}`. He tells the article like a good radio feature, directly to the listener.
- **Two hosts (only on request):** `A` (Ben) and `B` (Anna), roles below.

## Writing for one host
- One line (`turn`) is a paragraph of 2 to 4 sentences, 30 to 70 words. Shorter lines for punchlines. This lets you re-record single paragraphs with `--redo`.
- Dramaturgy as below (opening, core, close). Address the listener directly ("Sie" formal or "du" informal, choose one, "du" when in doubt), but never with "Stell dir vor" ("imagine ...").
- The questions and objections a second host would raise are asked by the host himself, as a rhetorical question with an answer: "Und warum ist das ein Problem? Weil ..." ("And why is that a problem? Because ..."). No more than once per section.
- Make the structure audible: short transitions ("Zweitens: ..." = "Second: ...", "Das Beispiel dazu:" = "The example:"), never read headings aloud.
- Pauses: the same speaker continuing gets a shorter pause between paragraphs (automatic).

## Roles with two hosts: owners and a real conversation
Each host owns topic areas, but it must sound like a conversation, not like two people reading out parts of an article. The failure to avoid: the hosts read out parts, and the second host interacts too little.

**How to build it**
1. Divide the article into 3 to 5 topic areas (usually the headings). Assign them alternately: A gets 1, 3, 5, B gets 2, 4. Opening and close go to different hosts.
2. Within an area the owner speaks in **short blocks of 25 to 60 words** (never over 75), then the other host answers right away, then the owner continues. Plan **5 to 8 lines per area**, so the speakers change every 20 to 30 words on average.
3. The other host's reply is a **real reaction of 12 to 45 words**, one of these kinds: (a) says it in their own words and adds an angle; (b) doubt or objection; (c) an everyday analogy; (d) a question with their own guess; (e) finishes the other's sentence; (f) light humor. Never a bare "Und warum?" ("And why?").
4. **Open with a reaction that refers back**: pick up a word of the previous line ("Archäologie? Graben wir also alten Code aus?" = "Archaeology? So we dig up old code?"), use markers ("Moment" = "Wait", "Genau" = "Exactly", "Hm, aber" = "Hm, but", "Okay, und dann?" = "Okay, and then?") and the hosts' names ("Danke, Ben." = "Thanks, Ben.", "Das übergebe ich dir, Anna." = "I hand that over to you, Anna."). At least 40 percent of the lines should open that way.
5. **Do not recite the article.** Retell in spoken language, do not read its sentences or lists aloud. Split lists between the hosts (one names two items, the other the rest). Use at most one quote verbatim, on purpose.
6. Natural speech: fragments, interruptions ("Moment, du meinst ..." = "Wait, you mean ..."), picking up a thought again, small disagreements that the article resolves. Hand over between areas by name.
7. **Delivery:** the voice copies the reference clip's expressiveness and follows punctuation. Vary the rhythm with question marks, short exclamations, commas where a breath belongs, and sentences of different length. A long flat declarative line sounds monotone, especially for the woman's voice.

**Measurable rules, check before rendering** (`scripts/check_script.py` does this)
- Word share per host **40 to 60 percent**.
- No line over **75 words**. At least **words divided by 30** lines (about 35 to 45 lines for 6 minutes).
- Hosts alternate, the same host never speaks twice in a row.
- At most **every third line** under 12 words, never two short lines in a row from the same host, at least a quarter of each host's lines over 25 words.
- At least 40 percent of lines open with a reaction marker, the hosts address each other by name at least three times in total.
- No more than two question lines in a row.

**Effect:** the hosts differ by their areas and perspective (A thinks strategically, B concretely from practice), not by question and answer. Occasional disagreement is welcome as long as the article is not bent. No invented personal experiences, only conclusions and analogies.

## Dramaturgy
1. **Opening (10 percent):** a question or surprising number from the article, no "Willkommen zu..." ("Welcome to ..."). The podcast's name at most once.
2. **Core (80 percent):** one section per main idea: claim, example, objection, resolution. Every line brings new information or a reaction with an addition of its own.
3. **Close (10 percent):** an insight that stays, plus an open question. No stock summary.

## Anti-patterns (do not use)
- **"Stell dir vor ..."** ("Imagine ...") and variants ("Stellen Sie sich vor", "Nehmen wir mal an, du ..." = "Let us assume you ..."): sounds like a patronizing explainer and is a podcast cliché. Tell the example directly: "Ein Team lässt den Agenten morgens ein Feature bauen. Nachmittags versteht es keiner mehr." ("A team lets the agent build a feature in the morning. By afternoon nobody understands it.")
- Greeting phrases ("Willkommen zu ..." = "Welcome to ...", "Heute sprechen wir über ..." = "Today we talk about ..."), closing phrases ("Das war's für heute" = "That's it for today").
- "Spannende Frage!" ("Interesting question!"), "Gute Frage" ("Good question") as the other host's reaction, "Absolut!" ("Absolutely!") as constant agreement.
- "In der heutigen schnelllebigen Welt" ("In today's fast-moving world"), "tauchen wir ein" ("let's dive in"), "Game Changer".
- Rhetorical lists of three in every second sentence.
- Repeated recapping ("Also, wenn ich das richtig verstehe ..." = "So, if I understand correctly ...") more than once per section.

## Speakable text
- Short sentences, 8 to 25 words, lines mostly 1 to 3 sentences. An occasional long line for an explanation.
- **Short interjections sparingly:** "Moment, wirklich?" ("Wait, really?"), "Genau." ("Exactly.") at most every third line, and never as a host's only contribution to an area (see roles).
- Natural filler words ("also" = "so", "naja" = "well", "klar" = "sure"), but sparingly. Do not write out "ähm" ("um"), Qwen turns it into stumbling.
- Write numbers, abbreviations and technical terms the way they are spoken: "zwanzig Prozent" (twenty percent), "ca." as "circa", years written out, no parentheses, no URLs, no Markdown characters, no emoji.
- **No abbreviations in capitals.** Qwen reads letters the English way: "KI" becomes "Ki", "K I" becomes "kay I". Always spell out: "künstliche Intelligenz" ("artificial intelligence", not "KI", not "K I"), "Softwaresysteme" ("software systems") instead of "IT-Systeme", "Programmierschnittstelle" ("programming interface") instead of "API". Ordinary words without a capital run (Legacy, Dashboard, Review) are fine. `scripts/check_script.py` reports every such abbreviation.
- Foreign words that sound wrong: write them close to the sound and listen again.
- No stage directions in the text ("[lacht]"). Style comes from punctuation and sentence length, per-line instructions have no effect on the clone.
- Stay faithful to the article: invent nothing. What is not in it is not claimed. Own analogies are allowed, but must be recognizable as such.

## Length
Spoken about 150 words per minute (German), before the tempo factor. Guide values for the final audio at tempo 1.2:
| Duration | Words | Lines (approx.) |
|---|---|---|
| 3 min | 550 | 18 to 22 |
| 6 min | 1050 | 35 to 45 |
| 10 min | 1800 | 60 to 70 |
| 15 min | 2700 | 90 to 100 |

## Other formats
- **Interview:** host asks, expert (in the author's name) answers. Answers longer, questions short.
- **Debate:** two positions the article supports, fair, with a close that honors both.
- **Three speakers:** host plus two voices. Only on request, every extra voice needs its own description.

## Script JSON
```json
{
  "title": "Episode title",
  "language": "de",
  "speakers": {
    "A": {"name": "Ben"},
    "B": {"name": "Anna"}
  },
  "turns": [
    {"s": "A", "text": "Das Spannende daran: ..."},
    {"s": "B", "text": "Moment, wirklich?"}
  ]
}
```
Leave out `voice_description` per speaker to use the tested default voices (A: man, B: woman). Leaving out `language` gives German.
