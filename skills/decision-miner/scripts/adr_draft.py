#!/usr/bin/env python3
"""decision-miner, on request only: a draft ADR for an adr-ready decision, built from its verified quotes.

Refuses any decision whose verdict is not adr-ready: for those the output is the list of open questions,
not a draft. The draft contains nothing but headings, the decision's title and the quotes with references.

Usage: adr_draft.py --out <run folder> D012 [D034 ...]   -> <run folder>/adr/D012.md
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dm_common import read_jsonl  # noqa: E402

SECTIONS = [("context", "Context"), ("decision", "Decision"), ("rationale", "Rationale"),
            ("alternatives", "Alternatives considered"), ("consequences", "Consequences")]


def ref(q):
    where = {"message": "commit message", "diff": "diff of %s" % q.get("path")}.get(
        q["source"]) or "%s, lines %s" % (q["path"], q["lines"])
    label = "%s, %s" % (q["short"], where)
    return "[%s](%s)" % (label, q["url"]) if q.get("url") else label


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("ids", nargs="+")
    args = ap.parse_args()
    decisions = {d["id"]: d for d in read_jsonl(os.path.join(args.out, "decisions.jsonl"))}
    os.makedirs(os.path.join(args.out, "adr"), exist_ok=True)
    status = 0
    for did in args.ids:
        d = decisions.get(did)
        if not d:
            print("%s: no such decision" % did)
            status = 1
            continue
        if d["verdict"] != "adr-ready":
            print("%s: verdict is %s, no draft. Open questions instead:" % (did, d["verdict"]))
            for q in d["questions"]:
                print("  - %s" % q["question"])
            status = 1
            continue
        lines = ["# %s" % d["title"], "",
                 "Draft from the repository only (decision-miner %s, %s, %s). Every statement is a verbatim quote; "
                 "rewrite it into prose with the people who made the decision." % (d["id"], d["short"], d["date"][:10]),
                 "", "Status: in the code since %s (status to be confirmed)" % d["date"][:10], ""]
        for key, title in SECTIONS:
            lines += ["## " + title, ""]
            fld = d["adr"][key]
            for q in fld["quotes"]:
                lines.append("> %s" % q["text"].replace("\n", "\n> "))
                lines += ["", "— %s" % ref(q), ""]
            for s in fld.get("signals") or []:
                lines += ["Diff: %s (%s)" % (s["detail"], s["short"]), ""]
        path = os.path.join(args.out, "adr", did + ".md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
        print("%s -> %s" % (did, path))
    sys.exit(status)


if __name__ == "__main__":
    main()
