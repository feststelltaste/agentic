#!/usr/bin/env python3
"""decision-miner step 4: validate the model's classification and assemble decisions. No LLM.

Checks every classified decision against step 1 and the repository:
- every candidate sent to the model is classified once; every signal id exists in signals.jsonl and belongs
  to the candidate (or to one listed in also_candidates); enums are valid;
- the model wrote no evidence of its own (evidence, commit, date, files, verdict are copied or computed here);
- every quote occurs verbatim (whitespace aside, shortened only with "...") in its cited source at the cited
  commit: the commit message (`git show -s --format=%B`) or the file at that commit (`git show <hash>:<path>`)
  within the cited line range;
- every field that is not found has a question.

A field's status stands only with evidence: without a valid quote (or, for "decision", a valid signal) it is
"missing". The verdict is computed from the rules in signals.yaml. Any failure makes the run fail (exit 1).

Reads from --out:  run.json, signals.jsonl, commits.jsonl, candidates.jsonl, classified/*.jsonl
Writes into --out: decisions.jsonl, validation.json (all failures and warnings)
"""
import argparse
import glob
import json
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dm_common import CHANGES, RELEVANCE, REVERSIBILITY, categories, git, github_base, load_config, norm_ws, \
    read_jsonl, write_jsonl  # noqa: E402

MODEL_MUST_NOT_WRITE = ("evidence", "commit", "commits", "date", "files", "verdict", "author", "url")
ELLIPSIS = re.compile(r"\s*(?:…|\.\.\.)\s*")
MIN_QUOTE_CHARS = 10


class Sources:
    """Reads commit messages and files at a commit, cached; the worktree pseudo-commit reads from disk."""

    def __init__(self, repo, base=None):
        self.repo = repo
        self.base = base
        self.cache = {}

    def resolve(self, ref):
        if ref == "WORKTREE":
            return ref
        key = ("rev", ref)
        if key not in self.cache:
            self.cache[key] = git(self.repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}", check=False).strip()
        return self.cache[key]

    def merged(self, sha, parents):
        """All commits a merge brought in (first parent..merge), not only the ones listed in the batch."""
        if sha == "WORKTREE":
            base = self.base
            if not base:
                return []
            out = git(self.repo, "rev-list", "%s..HEAD" % base, check=False)
            return out.split()
        if len(parents) < 2:
            return []
        key = ("merged", sha)
        if key not in self.cache:
            self.cache[key] = git(self.repo, "rev-list", "%s..%s" % (parents[0], sha), check=False).split()
        return self.cache[key]

    def message(self, sha):
        key = ("msg", sha)
        if key not in self.cache:
            self.cache[key] = git(self.repo, "show", "-s", "--format=%B", sha, check=False)
        return self.cache[key]

    def diff(self, sha, path):
        key = ("diff", sha, path)
        if key not in self.cache:
            self.cache[key] = git(self.repo, "show", "--format=", "--first-parent", "-m", "-U0", sha, "--", path,
                                  check=False)
        return self.cache[key]

    def worktree_diff(self, path):
        key = ("wdiff", path)
        if key not in self.cache:
            out = git(self.repo, "diff", "-U0", self.base, "--", path, check=False) if self.base else ""
            if not out and os.path.exists(os.path.join(self.repo, path)):
                with open(os.path.join(self.repo, path), encoding="utf-8", errors="replace") as fh:
                    out = "\n".join("+" + ln for ln in fh.read().split("\n"))
            self.cache[key] = out
        return self.cache[key]

    def file(self, sha, path):
        key = ("file", sha, path)
        if key not in self.cache:
            if sha == "WORKTREE":
                try:
                    with open(os.path.join(self.repo, path), encoding="utf-8", errors="replace") as fh:
                        self.cache[key] = fh.read()
                except OSError:
                    self.cache[key] = None
            else:
                out = git(self.repo, "show", "%s:%s" % (sha, path), check=False, binary=True)
                self.cache[key] = out.decode("utf-8", "replace") if out else None
        return self.cache[key]


COMMENT_PREFIX = re.compile(r"^\s*(?:/\*\*?|\*/|\*|//+|#+|<!--|-->|--)\s?", re.M)
TAG = re.compile(r"<[^>\n]{1,200}>")


def quote_in(text, haystack):
    """The quote occurs verbatim, or verbatim once line-leading comment markers (* // # <!--) and inline
    HTML/XML tags are taken out of the source. The quote itself is never altered except for whitespace."""
    if _quote_in(text, haystack):
        return True
    stripped = TAG.sub("\0", COMMENT_PREFIX.sub("", haystack or ""))
    # where a tag stood right before punctuation, leave no space ("<code>DataSource</code>," -> "DataSource,")
    stripped = re.sub(r"\0+(?=[,.;:!?)])", "", stripped).replace("\0", " ")
    return _quote_in(text, stripped)


def _quote_in(text, haystack):
    """All parts of a quote (split at an ellipsis) occur in order in the haystack, whitespace normalized."""
    parts = [norm_ws(p) for p in ELLIPSIS.split(text or "") if norm_ws(p)]
    hay = norm_ws(haystack)
    if not parts or sum(len(p) for p in parts) < MIN_QUOTE_CHARS:
        return False
    pos = 0
    for p in parts:
        i = hay.find(p, pos)
        if i < 0:
            return False
        pos = i + len(p)
    return True


def parse_lines(spec):
    m = re.fullmatch(r"\s*(\d+)\s*(?:[-–]\s*(\d+))?\s*", str(spec or ""))
    if not m:
        return None
    a = int(m.group(1))
    b = int(m.group(2) or a)
    return (a, b) if 1 <= a <= b else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="output folder of the run")
    ap.add_argument("--config", help="signals.yaml (default: the one next to the skill)")
    ap.add_argument("--only", nargs="*", help="check only these classified files (for checking one batch); "
                                              "decisions.jsonl is not written")
    args = ap.parse_args()

    cfg = load_config(args.config)
    cats = categories(cfg)
    rcfg = cfg.get("readiness", {})
    fields = rcfg.get("fields", ["context", "decision", "rationale", "alternatives", "consequences"])
    pointer_re = re.compile(rcfg.get("pointer_pattern", r"(?!)"))
    run = json.load(open(os.path.join(args.out, "run.json"), encoding="utf-8"))
    repo = run["repo"]
    src = Sources(repo, run.get("base"))
    gh = github_base(run.get("remote"))

    signals = {s["id"]: s for s in read_jsonl(os.path.join(args.out, "signals.jsonl"))}
    commits = {c["hash"]: c for c in read_jsonl(os.path.join(args.out, "commits.jsonl"))}
    cands = {c["id"]: c for c in read_jsonl(os.path.join(args.out, "candidates.jsonl"))}
    cand_of_signal = {s["id"]: cid for cid, c in cands.items() for s in c["signals"]}

    files = args.only or sorted(glob.glob(os.path.join(args.out, "classified", "*.jsonl")))
    errors, warnings = [], []
    classified = {}
    for path in files:
        with open(path, encoding="utf-8") as fh:
            for n, line in enumerate(fh, 1):
                if not line.strip():
                    continue
                where = "%s:%d" % (os.path.basename(path), n)
                try:
                    row = json.loads(line)
                except ValueError as exc:
                    errors.append("%s: not valid JSON (%s)" % (where, exc))
                    continue
                cid = row.get("candidate")
                if cid not in cands:
                    errors.append("%s: unknown candidate %r" % (where, cid))
                    continue
                if cid in classified:
                    errors.append("%s: candidate %s classified twice" % (where, cid))
                    continue
                classified[cid] = (where, row)
    if not args.only:
        for cid in cands:
            if cid not in classified:
                errors.append("candidate %s (%s) was sent to the model but not classified" % (cid, cands[cid]["short"]))

    def url_commit(sha):
        return "%s/commit/%s" % (gh, sha) if gh and sha != "WORKTREE" else None

    def url_file(sha, path, lines):
        if not gh or sha == "WORKTREE":
            return None
        return "%s/blob/%s/%s#L%d-L%d" % (gh, sha, path, lines[0], lines[1])

    decisions = []
    used_signals = defaultdict(list)
    mentioned_by = defaultdict(set)
    for cid in sorted(classified, key=lambda c: cands[c]["index"]):
        where, row = classified[cid]
        cand = cands[cid]
        own = {s["id"] for s in cand["signals"]}
        mentioned = set(row.get("skipped_signals") or [])
        for k, dec in enumerate(row.get("decisions") or [], 1):
            tag = "%s %s decision %d" % (where, cid, k)
            bad = []
            for key in MODEL_MUST_NOT_WRITE:
                if key in dec:
                    bad.append("the model wrote %r; evidence and verdict are copied or computed, never written" % key)
            also = dec.get("also_candidates") or []
            allowed = set(own)
            for other in also:
                if other not in cands:
                    bad.append("also_candidates names unknown candidate %r" % other)
                else:
                    allowed |= {s["id"] for s in cands[other]["signals"]}
            sig_ids = dec.get("signals") or []
            if not sig_ids:
                bad.append("no signals: a decision without evidence")
            for sid in sig_ids:
                if sid not in signals:
                    bad.append("signal %r does not exist in signals.jsonl" % sid)
                elif sid not in allowed:
                    bad.append("signal %r belongs to %s, not to this candidate or its also_candidates"
                               % (sid, cand_of_signal.get(sid, "no sent candidate")))
            if not any(s in own for s in sig_ids):
                bad.append("none of the signals belongs to the candidate itself")
            mentioned |= set(sig_ids)
            title = (dec.get("title") or "").strip()
            if not title or len(title) > 160 or "\n" in title:
                bad.append("title must be one line of 1 to 160 characters")
            for key, allowed_vals in (("category", cats), ("change", CHANGES), ("relevance", RELEVANCE),
                                      ("reversibility", REVERSIBILITY)):
                if dec.get(key) not in allowed_vals:
                    bad.append("%s %r not in %s" % (key, dec.get(key), allowed_vals))
            for key in ("relevance_why", "reversibility_why"):
                if not (dec.get(key) or "").strip():
                    bad.append("%s is empty" % key)
            evidence = [signals[s] for s in sig_ids if s in signals]
            if dec.get("change") == "reverted" and not any(e["change"] == "removed" or downgrade(e) for e in evidence):
                bad.append("change 'reverted' without any removed signal or version downgrade")
            if bad:
                errors += ["%s: %s" % (tag, b) for b in bad]
                continue

            ev_commits = []
            for e in sorted(evidence, key=lambda e: e["index"]):
                if e["commit"] not in ev_commits:
                    ev_commits.append(e["commit"])
            # commits a quote may cite: evidence commits and the commits merged by them
            quotable = {}
            for h in ev_commits:
                quotable[h] = h
                for full in src.merged(h, commits.get(h, {}).get("parents") or []):
                    quotable[full] = h

            # a version upgrade (or its back-out) of a technology already in use is not an architecture decision:
            # evidence that consists only of dependency version changes makes it "no", whatever the model said
            upgrade_only = is_upgrade(evidence)
            if upgrade_only and not rcfg.get("upgrades_are_decisions", False) and dec["relevance"] != "no":
                warnings.append("%s: evidence is only version changes, an upgrade: relevance %s set to no"
                                % (tag, dec["relevance"]))
                dec = dict(dec, relevance="no", relevance_why="Version upgrade of a technology already in use "
                           "(evidence is only version changes); not an architecture decision.")
            assessed = dec["relevance"] in ("yes", "maybe")
            adr_in = dec.get("adr") or {}
            questions_in = dec.get("questions") or {}
            adr_out, questions = {}, []
            for field in fields:
                f = adr_in.get(field) or {}
                claimed = f.get("status", "missing")
                if claimed not in ("found", "partial", "missing"):
                    errors.append("%s: adr.%s status %r not in found, partial, missing" % (tag, field, claimed))
                    claimed = "missing"
                quotes_out = []
                for q in f.get("quotes") or []:
                    ok, info = check_quote(q, quotable, src, url_commit, url_file)
                    if ok:
                        quotes_out.append(info)
                    else:
                        errors.append("%s: adr.%s quote fails: %s (quote: %r)" % (tag, field, info,
                                                                                  (q.get("text") or "")[:120]))
                fsigs = []
                for sid in f.get("signals") or []:
                    if field != "decision":
                        errors.append("%s: adr.%s may not be backed by signals, only by quotes" % (tag, field))
                    elif sid not in sig_ids:
                        errors.append("%s: adr.decision cites signal %r that is not in the decision's signals"
                                      % (tag, sid))
                    else:
                        s = signals[sid]
                        fsigs.append({"signal": sid, "commit": s["commit"], "short": s["short"],
                                      "detail": s["detail"], "files": s["files"], "lines": s["lines"],
                                      "url": url_commit(s["commit"])})
                status = claimed if (quotes_out or fsigs) else "missing"
                # a commit subject names what changed; alone it cannot make context, rationale, alternatives or
                # consequences "found" (rule in signals.yaml: readiness.subject_only_max)
                cap = rcfg.get("subject_only_max", "partial")
                if status == "found" and field != "decision" and quotes_out and cap == "partial" and \
                        all(q["source"] == "message" and is_subject(q, src) and
                            not re.search(rcfg.get("reason_markers", r"(?!)"), q["text"]) for q in quotes_out):
                    status = "partial"
                    warnings.append("%s: adr.%s rests on the commit subject only, counted as partial" % (tag, field))
                if claimed != "missing" and status == "missing":
                    warnings.append("%s: adr.%s claimed %s without valid evidence, counted as missing"
                                    % (tag, field, claimed))
                adr_out[field] = {"status": status, "claimed": claimed, "quotes": quotes_out, "signals": fsigs}
                if assessed and status != "found":
                    qtext = (questions_in.get(field) or "").strip()
                    if not qtext.endswith("?"):
                        errors.append("%s: adr.%s is %s but has no question (a question ends with '?')"
                                      % (tag, field, status))
                    else:
                        questions.append({"field": field, "question": qtext})
            verdict = compute_verdict(adr_out, rcfg) if assessed else "not-assessed"

            # the decision is dated by the candidate that holds it; also_candidates are earlier or later evidence
            first = commits[cand["commit"]]
            ev_commits.sort(key=lambda h: (h != first["hash"], commits[h]["index"]))
            msgs = " ".join([commits[h]["message"] for h in ev_commits] +
                            [m for h in ev_commits for m in commits[h].get("merged_messages") or []])
            pointers = sorted(set("#" + m.group(1) for m in pointer_re.finditer(msgs)), key=lambda p: int(p[1:]))
            rq = adr_out.get("rationale", {}).get("quotes") or []
            decision = {
                "id": None, "candidate": cid, "also_candidates": also, "title": title,
                "category": dec["category"], "change": dec["change"],
                "relevance": dec["relevance"], "relevance_why": dec["relevance_why"],
                "reversibility": dec["reversibility"], "reversibility_why": dec["reversibility_why"],
                "interpretation": ["category", "change", "relevance", "relevance_why", "reversibility",
                                   "reversibility_why", "title"],
                "date": first["date"], "commit": first["hash"], "short": first["short"], "author": first["author"],
                "commits": [{"hash": h, "short": commits[h]["short"], "date": commits[h]["date"],
                             "author": commits[h]["author"], "url": url_commit(h)} for h in ev_commits],
                "message": first["message"][:4000],
                "url": url_commit(first["hash"]),
                "baseline": bool(cand.get("baseline")),
                "evidence": [{k: e[k] for k in ("id", "commit", "short", "date", "kind", "subject", "category",
                                                "change", "detail", "files", "lines")} for e in evidence],
                "adr": adr_out, "verdict": verdict, "questions": questions, "pointers": pointers,
                "rationale": rq[0]["text"] if rq else "implicit",
                "links": [],
            }
            for sid in sig_ids:
                used_signals[sid].append(len(decisions))
            decisions.append(decision)
        mentioned_by[cid] |= mentioned
    used_anywhere = set().union(*mentioned_by.values()) if mentioned_by else set()
    for cid in sorted(classified, key=lambda c: cands[c]["index"]):
        own = {s["id"] for s in cands[cid]["signals"]}
        where = classified[cid][0]
        unmentioned = own - used_anywhere
        if unmentioned:
            warnings.append("%s %s: %d signals neither in a decision nor in skipped_signals: %s"
                            % (where, cid, len(unmentioned), ", ".join(sorted(unmentioned)[:6])))
    for sid, idx in used_signals.items():
        if len(idx) > 1:
            warnings.append("signal %s is evidence of %d decisions" % (sid, len(idx)))

    # ids in time order, then links between decisions from the candidate links (same subject)
    decisions.sort(key=lambda d: (commits[d["commit"]]["index"], d["title"]))
    for n, d in enumerate(decisions, 1):
        d["id"] = "D%03d" % n
    by_subject = defaultdict(list)    # subject -> [(index, decision id, change)]
    for d in decisions:
        for e in d["evidence"]:
            by_subject[e["subject"]].append((commits[e["commit"]]["index"], d["id"], e["change"]))
    pairs = {}
    for subject, evs in by_subject.items():
        evs.sort()
        last = {}
        for _, did, change in evs:
            if change == "removed" and last.get("introduced") and last["introduced"] != did:
                pairs.setdefault((last["introduced"], did, "removed"), []).append(subject)
            if change == "introduced" and last.get("removed") and last["removed"] != did:
                pairs.setdefault((last["removed"], did, "reintroduced"), []).append(subject)
            if change in ("introduced", "removed"):
                last = {change: did}
    by_id = {d["id"]: d for d in decisions}
    for (a, b, kind), subjects in pairs.items():
        # read from the decision that carries the link: "removed later by D066", "removes earlier D023"
        forward, backward = {"removed": ("removed later by", "removes earlier"),
                             "reintroduced": ("reintroduced later by", "reintroduces earlier")}[kind]
        by_id[a]["links"].append({"to": b, "type": forward, "subjects": subjects})
        by_id[b]["links"].append({"to": a, "type": backward, "subjects": subjects})

    report = {"errors": errors, "warnings": warnings, "decisions": len(decisions),
              "classified_candidates": len(classified), "sent_candidates": len(cands),
              "quotes_checked": sum(len(f["quotes"]) for d in decisions for f in d["adr"].values()),
              "links": len(pairs)}
    with open(os.path.join(args.out, "validation.json" if not args.only else "validation-partial.json"), "w",
              encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    if not args.only:
        write_jsonl(os.path.join(args.out, "decisions.jsonl"), decisions)
    for w in warnings[:40]:
        print("warning:", w)
    for e in errors[:80]:
        print("ERROR:", e)
    print("validate: %d candidates classified of %d, %d decisions, %d quotes verified, %d links, %d errors, "
          "%d warnings%s" % (len(classified), len(cands), len(decisions), report["quotes_checked"], len(pairs),
                             len(errors), len(warnings), "" if args.only else
                             " -> " + os.path.join(args.out, "decisions.jsonl")))
    sys.exit(1 if errors else 0)


def check_quote(q, quotable, src, url_commit, url_file):
    text = q.get("text") or ""
    kind = q.get("source")
    ref = (q.get("commit") or "").strip()
    if not ref:
        return False, "no commit"
    sha = src.resolve(ref)
    if not sha:
        return False, "commit %r not found" % ref
    if sha not in quotable:
        return False, "commit %s is neither an evidence commit of this decision nor merged by one" % ref
    if kind == "message":
        if sha == "WORKTREE":
            return False, "the worktree pseudo-commit has no quotable message; cite a commit since the base"
        msg = src.message(sha)
        if not quote_in(text, msg):
            return False, "text not found verbatim in the message of %s" % sha[:7]
        return True, {"source": "message", "commit": sha, "short": sha[:7], "text": text,
                      "context": msg.strip()[:3000], "url": url_commit(sha)}
    if kind == "file":
        path = (q.get("path") or "").strip().lstrip("/")
        lines = parse_lines(q.get("lines"))
        if not path or not lines:
            return False, "a file quote needs path and lines (e.g. \"12-14\")"
        content = src.file(sha, path)
        if content is None:
            return False, "file %s does not exist at %s" % (path, sha[:7])
        all_lines = content.split("\n")
        if lines[1] > len(all_lines):
            return False, "lines %d-%d beyond the end of %s (%d lines) at %s" % (lines + (path, len(all_lines), sha[:7]))
        window = "\n".join(all_lines[lines[0] - 1:lines[1]])
        if not quote_in(text, window):
            where = "elsewhere in the file" if quote_in(text, content) else "not in the file at all"
            return False, "text not within %s lines %d-%d at %s (%s)" % (path, lines[0], lines[1], sha[:7], where)
        ctx_a, ctx_b = max(1, lines[0] - 2), min(len(all_lines), lines[1] + 2)
        context = "\n".join("%5d  %s" % (i, all_lines[i - 1]) for i in range(ctx_a, ctx_b + 1))
        return True, {"source": "file", "commit": sha, "short": sha[:7] if sha != "WORKTREE" else "worktree",
                      "path": path, "lines": "%d-%d" % lines, "text": text, "context": context,
                      "url": url_file(sha, path, lines)}
    if kind == "diff":
        path = (q.get("path") or "").strip().lstrip("/")
        if not path:
            return False, "a diff quote needs the path of the changed file"
        if sha == "WORKTREE":
            diff = src.worktree_diff(path)
        else:
            diff = src.diff(sha, path)
        changed = "\n".join(ln[1:] for ln in diff.split("\n")
                            if ln[:1] in "+-" and not ln.startswith(("+++", "---")))
        if not quote_in(text, changed):
            return False, "text not found in the added or removed lines of %s in %s" % (path, sha[:7])
        ctx = "\n".join(ln for ln in diff.split("\n") if ln[:1] in "+-@")[:3000]
        return True, {"source": "diff", "commit": sha, "short": sha[:7] if sha != "WORKTREE" else "worktree",
                      "path": path, "text": text, "context": ctx, "url": url_commit(sha)}
    return False, "source must be 'message', 'file' or 'diff', not %r" % kind


def is_upgrade(evidence):
    """At least one dependency version change, and otherwise only what comes with an upgrade: modules of the same
    group added or removed (a module split or rename) and configuration keys renamed."""
    def group(e):
        dep = e["subject"].split(":", 1)[1] if e["subject"].startswith("dep:") else ""
        dep = dep[len("plugin:"):] if dep.startswith("plugin:") else dep
        return dep.split(":")[0]
    changed = [e for e in evidence if e["kind"] == "dependency" and e["change"] == "changed"]
    if not changed:
        return False
    groups = {group(e) for e in changed}
    for e in evidence:
        if e in changed or e["kind"] == "config":
            continue
        if e["kind"] == "dependency" and any(group(e) == g or group(e).startswith(g + ".") or g.startswith(group(e) + ".")
                                             for g in groups):
            continue
        return False
    return True


def is_subject(q, src):
    subject = norm_ws(src.message(q["commit"]).strip().split("\n", 1)[0])
    text = norm_ws(ELLIPSIS.sub(" ", q["text"]))
    return bool(text) and text in subject


def downgrade(sig):
    """A dependency signal whose major version went down (a back-out of an upgrade)."""
    if sig.get("kind") != "dependency":
        return False

    def num(v):
        m = re.match(r"\D*(\d+)(?:\.(\d+))?", str(v or ""))
        return (int(m.group(1)), int(m.group(2) or 0)) if m else None
    b, a = num(sig.get("before")), num(sig.get("after"))
    return sig.get("kind") == "dependency" and b is not None and a is not None and a < b


def compute_verdict(adr, rcfg):
    for name, rule in (rcfg.get("verdicts") or {}).items():
        rule = rule or {}
        if all(adr.get(f, {}).get("status") == "found" for f in rule.get("all_found", [])) and \
                all(adr.get(f, {}).get("status") == "found" for f in rule.get("found", [])):
            return name
    return "not-reconstructable"


if __name__ == "__main__":
    main()
