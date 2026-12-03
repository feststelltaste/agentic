#!/usr/bin/env python3
"""decision-miner step 2: group signals into candidate decisions, link introductions to removals, filter
noise, cap what goes to the model, and write batch files for classification. Deterministic, no LLM.

Reads from --out:  signals.jsonl, commits.jsonl, excerpts.jsonl, run.json
Writes into --out: candidates.jsonl (sent to the model), candidates_cut.jsonl, candidates_stats.json,
                   batches/batch-NN.md (one per batch, for the model to read)
"""
import argparse
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dm_common import load_config, read_jsonl, write_jsonl  # noqa: E402

MAX_MERGED_MESSAGES = 20


def link_subjects(signals_by_cand, order):
    """Per subject, connect an introduction to its later removal, and a removal to a re-introduction."""
    events = defaultdict(list)   # subject -> [(index, cand, change)]
    for cid, sigs in signals_by_cand.items():
        for s in sigs:
            events[s["subject"]].append((order[cid], cid, s["change"]))
    links = []
    for subject, evs in events.items():
        evs.sort()
        last_intro, last_removed = None, None
        for _, cid, change in evs:
            if change == "introduced":
                if last_removed and last_removed != cid:
                    links.append({"subject": subject, "from": last_removed, "to": cid, "type": "reintroduced"})
                last_intro, last_removed = cid, None
            elif change == "removed":
                if last_intro and last_intro != cid:
                    links.append({"subject": subject, "from": last_intro, "to": cid, "type": "removed"})
                last_removed, last_intro = cid, None
    return links


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="the folder signals.py wrote into")
    ap.add_argument("--config", help="signals.yaml (default: the one next to the skill)")
    ap.add_argument("--max", type=int, help="override candidates.max_to_model")
    args = ap.parse_args()

    cfg = load_config(args.config)
    ccfg = cfg.get("candidates", {})
    cap = args.max or ccfg.get("max_to_model", 150)
    min_weight = ccfg.get("min_weight", 2)
    run = json.load(open(os.path.join(args.out, "run.json"), encoding="utf-8"))
    worktree = run["mode"] == "worktree"
    excerpt_budget = ccfg.get("excerpt_lines", 60) * (5 if worktree else 1)
    batch_size = ccfg.get("batch_size", 25)

    signals = read_jsonl(os.path.join(args.out, "signals.jsonl"))
    commits = {c["hash"]: c for c in read_jsonl(os.path.join(args.out, "commits.jsonl"))}
    excerpts = {e["commit"]: e["files"] for e in read_jsonl(os.path.join(args.out, "excerpts.jsonl"))}

    by_commit = defaultdict(list)
    for s in signals:
        by_commit[s["commit"]].append(s)
    ordered = sorted(by_commit, key=lambda h: commits[h]["index"])
    cands = {}
    order = {}
    for n, h in enumerate(ordered, 1):
        cid = "C%04d" % n
        c = commits[h]
        sigs = by_commit[h]
        cands[cid] = {"id": cid, "commit": h, "short": c["short"], "date": c["date"], "author": c["author"],
                      "index": c["index"], "weight": round(sum(s["weight"] for s in sigs), 2),
                      "baseline": n == 1 and not worktree and not run.get("start_state"),
                      "subjects": sorted({s["subject"] for s in sigs}), "_signals": sigs}
        order[cid] = c["index"]

    links = link_subjects({cid: c["_signals"] for cid, c in cands.items()}, order)
    for ln in links:
        cands[ln["from"]].setdefault("links", []).append({"subject": ln["subject"], "other": ln["to"],
                                                          "role": {"removed": "removed later by", "reintroduced": "reintroduced later by"}[ln["type"]]})
        cands[ln["to"]].setdefault("links", []).append({"subject": ln["subject"], "other": ln["from"],
                                                        "role": {"removed": "removes earlier", "reintroduced": "reintroduces earlier"}[ln["type"]]})

    noise = [c for c in cands.values() if c["weight"] < min_weight]
    pool = sorted((c for c in cands.values() if c["weight"] >= min_weight), key=lambda c: (-c["weight"], c["index"]))
    sent_ids = {c["id"] for c in pool[:cap]}
    partners = set()
    for cid in list(sent_ids):
        for ln in cands[cid].get("links", []):
            if ln["other"] not in sent_ids and cands[ln["other"]]["weight"] >= min_weight:
                partners.add(ln["other"])
    sent_ids |= partners
    cut = [c for c in pool if c["id"] not in sent_ids]

    sent = []
    for cid in sorted(sent_ids, key=lambda i: cands[i]["index"]):
        c = cands[cid]
        commit = commits[c["commit"]]
        exc, budget = {}, excerpt_budget
        for path, info in (excerpts.get(c["commit"]) or {}).items():
            if budget <= 0:
                exc[path] = {"status": info["status"], "lines": ["... cut, excerpt budget used up"]}
                continue
            exc[path] = {"status": info["status"], "lines": info["lines"][:budget]}
            budget -= len(exc[path]["lines"])
        row = {k: v for k, v in c.items() if not k.startswith("_")}
        row.update(message=commit["message"], merged_messages=(commit.get("merged_messages") or [])[:MAX_MERGED_MESSAGES],
                   files_in_commit=commit["file_count"], partner_of_capped=cid in partners,
                   signals=[{k: s[k] for k in ("id", "kind", "rule", "subject", "category", "change", "detail", "files",
                                               "lines")} for s in c["_signals"]],
                   excerpt=exc)
        sent.append(row)

    write_jsonl(os.path.join(args.out, "candidates.jsonl"), sent)
    write_jsonl(os.path.join(args.out, "candidates_cut.jsonl"),
                [{"id": c["id"], "short": c["short"], "date": c["date"], "weight": c["weight"],
                  "subjects": c["subjects"]} for c in sorted(cut, key=lambda c: c["index"])])
    stats = {"candidates_total": len(cands), "noise_below_min_weight": len(noise), "min_weight": min_weight,
             "cap": cap, "sent": len(sent), "added_as_link_partner": len(partners), "cut_by_cap": len(cut),
             "links": len(links), "batch_size": batch_size}
    with open(os.path.join(args.out, "candidates_stats.json"), "w", encoding="utf-8") as fh:
        json.dump(stats, fh, indent=2)

    bdir = os.path.join(args.out, "batches")
    os.makedirs(bdir, exist_ok=True)
    for old in os.listdir(bdir):
        if old.startswith("batch-") and old.endswith(".md"):
            os.remove(os.path.join(bdir, old))
    nb = 0
    for start in range(0, len(sent), batch_size):
        nb += 1
        name = "batch-%02d" % nb
        with open(os.path.join(bdir, name + ".md"), "w", encoding="utf-8") as fh:
            fh.write("# %s: candidates %d to %d of %d\n\n" % (name, start + 1, min(start + batch_size, len(sent)), len(sent)))
            fh.write("Classify every candidate below by the rules in references/classification.md of the skill.\n"
                     "Write one JSON object per candidate, one per line, to `classified/%s.jsonl` in the output "
                     "folder. Never write evidence: refer to signals by their id.\n\n" % name)
            for c in sent[start:start + batch_size]:
                fh.write(render_candidate(c))
    print("candidates: %d total, %d noise (weight < %s), %d sent (%d as link partners), %d cut by cap %d, "
          "%d links, %d batches -> %s" % (len(cands), len(noise), min_weight, len(sent), len(partners), len(cut), cap,
                                          len(links), nb, bdir))


def render_candidate(c):
    out = ["## %s  %s  %s  (weight %s%s)\n" % (c["id"], c["short"], c["date"][:10], c["weight"],
                                               ", BASELINE: first commit with signals" if c.get("baseline") else "")]
    out.append("Author: %s. Files in commit: %d.\n" % (c["author"], c["files_in_commit"]))
    out.append("\nCommit message:\n```\n%s\n```\n" % (c["message"][:3000] or "(empty)"))
    if c.get("merged_messages"):
        out.append("\nMessages of the merged commits:\n```\n%s\n```\n" % "\n---\n".join(m[:600] for m in c["merged_messages"]))
    if c.get("links"):
        out.append("\nLinks (same subject, found by the script):\n")
        for ln in c["links"]:
            out.append("- `%s`: %s %s\n" % (ln["subject"], ln["role"], ln["other"]))
    out.append("\nSignals:\n")
    for s in c["signals"]:
        out.append("- `%s` [%s, %s] %s\n" % (s["id"], s["category"], s["change"], s["detail"]))
        for ln in s["lines"][:4]:
            out.append("    - `%s`\n" % ln.replace("`", "'")[:220])
    if c.get("excerpt"):
        out.append("\nDiff excerpt (bounded):\n```diff\n")
        for path, info in c["excerpt"].items():
            out.append("### %s (%s)\n" % (path, info["status"]))
            out.append("\n".join(ln[:220] for ln in info["lines"]) + "\n")
        out.append("```\n")
    out.append("\n")
    return "".join(out)


if __name__ == "__main__":
    main()
