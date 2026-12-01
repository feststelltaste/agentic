#!/usr/bin/env python3
"""Check a podcast script (JSON) before rendering: word share, short lines, question runs, anti-patterns, abbreviations.

Usage: python3 check_script.py script.json
Exit code 1 if a rule from references/writing-the-script.md is violated.
"""
import json, re, sys
from collections import defaultdict

d = json.load(open(sys.argv[1], encoding="utf-8"))
sp, turns = d["speakers"], d["turns"]
words = defaultdict(int); lines = defaultdict(list)
for t in turns:
    n = len(t["text"].split()); words[t["s"]] += n; lines[t["s"]].append(n)
total = sum(words.values()); problems = []

print(f"{len(turns)} lines, {total} words, about {total / 150:.1f} min at 150 words/min, "
      f"about {total / 150 / 1.2:.1f} min at tempo 1.2")
for k, v in sp.items():
    ls = lines[k]
    if not ls:
        continue
    short = sum(1 for n in ls if n < 12); long_ = sum(1 for n in ls if n > 25)
    print(f"  {k} ({v.get('name', k)}): {words[k]} words = {100 * words[k] / total:.0f} %, {len(ls)} lines, "
          f"{short} under 12 words, {long_} over 25, longest {max(ls)}")
    if len(sp) == 2:  # share rules only make sense with two hosts
        if not 40 <= 100 * words[k] / total <= 60:
            problems.append(f"{k}: word share {100 * words[k] / total:.0f} % (target 40 to 60)")
        if short > len(ls) / 3:
            problems.append(f"{k}: {short} of {len(ls)} lines under 12 words (at most every third)")
        if long_ < len(ls) / 4:
            problems.append(f"{k}: only {long_} of {len(ls)} lines over 25 words (at least a quarter)")

if len(sp) == 1:  # one host: paragraphs of 2 to 4 sentences, not walls of text
    over = [i + 1 for i, t in enumerate(turns) if len(t["text"].split()) > 90]
    if over:
        problems.append(f"lines over 90 words (split into paragraphs of 30 to 70 words): {over}")
    if len(turns) < total / 60:
        problems.append(f"only {len(turns)} lines for {total} words (aim for at least {int(total / 60)})")

if len(sp) == 2:
    # interaction: short alternating lines, not long blocks that read like recitation
    over = [i + 1 for i, t in enumerate(turns) if len(t["text"].split()) > 75]
    if over:
        problems.append(f"lines over 75 words (split them, the other host reacts in between): {over}")
    if len(turns) < total / 30:
        problems.append(f"only {len(turns)} lines for {total} words (aim for at least {int(total / 30)}, average under 30 words)")
    same = [i + 1 for i in range(1, len(turns)) if turns[i]["s"] == turns[i - 1]["s"]]
    if same:
        problems.append(f"same host twice in a row at lines {same} (hand over to the other host)")
    names = [v.get("name", "") for v in sp.values()]
    if sum(txt_.count(n) for n in names for txt_ in [" ".join(t["text"] for t in turns)] if n) < 3:
        problems.append("the hosts never address each other by name (use each name at least once or twice)")
    react = re.compile(r"\b(du|dir|dich|deine?[mnrs]?|genau|stimmt|okay|oder|aber|also|moment|hm|ach|ja|nein|eben|richtig|klar)\b", re.I)
    hits = sum(1 for t in turns[1:] if react.search(" ".join(t["text"].split()[:12])))
    if hits < 0.4 * (len(turns) - 1):
        problems.append(f"only {hits} of {len(turns) - 1} lines open with a reaction to the previous line (aim for 40 percent)")

for k in sp:  # never two short lines in a row from the same host
    idx = [i for i, t in enumerate(turns) if t["s"] == k]
    for a, b in zip(idx, idx[1:]):
        if len(turns[a]["text"].split()) < 12 and len(turns[b]["text"].split()) < 12:
            problems.append(f"{k}: two short lines in a row (lines {a + 1} and {b + 1})")
run = 0  # never more than two question lines in a row
for i, t in enumerate(turns, 1):
    if t["text"].strip().endswith("?") and len(t["text"].split()) < 25:
        run += 1
        if run > 2:
            problems.append(f"more than two question lines in a row at line {i}")
    else:
        run = 0
txt = " ".join(t["text"] for t in turns)
# Anti-patterns for German scripts (phrases to avoid). Add English ones when writing English scripts.
for w in ["stell dir vor", "stellen sie sich vor", "spannende frage", "gute frage", "tauchen wir ein",
          "willkommen zu", "game changer", "let's dive in", "welcome to", "great question"]:
    if w in txt.lower():
        problems.append(f"anti-pattern in text: {w!r}")
# Abbreviations in capitals: Qwen reads letters the English way ("K I" becomes "kay I"). Spell them out.
ALLOWED = set()  # add brand names that are spoken as one word, e.g. {"NASA"}
for m in sorted(set(re.findall(r"\b(?:[A-ZÄÖÜ]\s){1,3}[A-ZÄÖÜ]\b|\b[A-ZÄÖÜ]{2,5}\b", txt)) - ALLOWED):
    problems.append(f"spell out abbreviation {m!r} (e.g. KI = künstliche Intelligenz), Qwen pronounces letters the English way")

print("\nOK" if not problems else "\nProblems:\n  - " + "\n  - ".join(dict.fromkeys(problems)))
sys.exit(1 if problems else 0)
