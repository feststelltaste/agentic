#!/usr/bin/env python3
"""Check that every statement of a background check folder is backed by a reference.

Usage:
    check_ledger.py INTEL_DIR [--max-age-days N]

Reads INTEL_DIR/ledger.jsonl and, if present, INTEL_DIR/report.md.

Errors (exit code 1):
  - malformed line, missing or duplicate id, unknown kind
  - fact without sources; source without quote; unknown source_class; stack block with
    missing technology or unknown layer/signal; stack fact source without source_class; url/register source without snapshot or accessed date
  - quote not found in the snapshot or file (compared with normalised whitespace and quotes)
  - file source whose line does not exist, or whose quote is not within +/- 3 lines of it
  - inference without based_on, or based_on pointing to a missing id or to a hypothesis
  - hypothesis with status supported/refuted but no valid "by" ids
  - report: an id in [brackets] that is not in the ledger; a content line without any id;
    a hypothesis id cited outside a section whose heading contains "hypothes"

Warnings (exit code 0 unless there are errors):
  - fact whose only sources are aggregators or forums, or with confidence low
  - source older than --max-age-days (default 730) by its "published" date
  - ledger entries never cited in the report

Standard library only.
"""
import argparse
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

SOURCE_CLASSES = {"register", "code", "own-technical", "job-required", "job-optional", "own-official",
                  "third-party-reference", "procurement", "product-docs", "review-portal", "footprint", "aggregator", "rumour"}
LAYERS = {"frontend", "backend", "data", "integration", "infrastructure", "delivery", "observability",
          "security-identity", "ai-ml", "business-apps", "website", "other"}
SIGNALS = {"runs", "builds-with", "hiring-for", "nice-to-have", "migrating-to", "migrating-from",
           "customer-of", "mentions"}
PREDICATES = {"makes", "operates", "sells", "owns", "parent-of", "acquired", "renamed-to", "uses"}
REQUIRED_FAMILIES = list("ABCDEFGHIP")
COVERAGE_RE = re.compile(r"^\s*[-*]?\s*([A-KP])\b[.:)]?\s*(done|blocked|not applicable)\b", re.I)
ID_RE = re.compile(r"\b([CIH]\d+)\b")
BRACKET_RE = re.compile(r"\[([^\]]*)\]")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = s.translate(str.maketrans({"„": '"', "“": '"', "”": '"', "’": "'", "‘": "'",
                                   " ": " ", "–": "-", "—": "-"}))
    return re.sub(r"\s+", " ", s).strip().lower()


def resolve(base: Path, ref: str) -> Path:
    p = Path(ref)
    return p if p.is_absolute() else base / p


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("intel_dir")
    ap.add_argument("--max-age-days", type=int, default=730)
    args = ap.parse_args()
    base = Path(args.intel_dir)
    errors, warnings = [], []

    ledger_path = base / "ledger.jsonl"
    if not ledger_path.exists():
        print(f"ERROR no ledger at {ledger_path}")
        return 1

    entries = {}
    for n, line in enumerate(ledger_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            e = json.loads(line)
        except json.JSONDecodeError as ex:
            errors.append(f"ledger:{n} not valid JSON ({ex.msg})")
            continue
        eid = e.get("id")
        if not eid or not ID_RE.fullmatch(eid):
            errors.append(f"ledger:{n} id missing or not of the form C1/I1/H1")
            continue
        if eid in entries:
            errors.append(f"ledger:{n} duplicate id {eid}")
        kind = e.get("kind")
        expected = {"C": "fact", "I": "inference", "H": "hypothesis"}[eid[0]]
        if kind != expected:
            errors.append(f"{eid}: kind must be '{expected}' for this id prefix, is '{kind}'")
        if not e.get("statement"):
            errors.append(f"{eid}: statement missing")
        entries[eid] = e

    today = date.today()
    for eid, e in entries.items():
        kind = e.get("kind")
        if kind == "fact":
            sources = e.get("sources") or []
            if not sources:
                errors.append(f"{eid}: fact without sources")
            for i, s in enumerate(sources, 1):
                tag = f"{eid} source {i}"
                quote = s.get("quote")
                stype = s.get("type")
                if not quote:
                    errors.append(f"{tag}: quote missing")
                    continue
                if stype in ("url", "register"):
                    if not s.get("ref"):
                        errors.append(f"{tag}: ref (URL) missing")
                    if not s.get("accessed"):
                        errors.append(f"{tag}: accessed date missing")
                    snap = s.get("snapshot")
                    if not snap:
                        errors.append(f"{tag}: snapshot missing, the quote cannot be checked")
                        continue
                    sp = resolve(base, snap)
                    if not sp.exists():
                        errors.append(f"{tag}: snapshot {snap} not found")
                        continue
                    if norm(quote) not in norm(sp.read_text(encoding="utf-8", errors="replace")):
                        errors.append(f"{tag}: quote not found in {snap}: \"{quote[:80]}\"")
                elif stype == "file":
                    fp = resolve(base, s.get("ref", ""))
                    line_no = s.get("line")
                    if not fp.is_file():
                        errors.append(f"{tag}: file {s.get('ref')} not found")
                        continue
                    lines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
                    if not isinstance(line_no, int) or not 1 <= line_no <= len(lines):
                        errors.append(f"{tag}: line {line_no} does not exist in {s.get('ref')} ({len(lines)} lines)")
                        continue
                    window = " ".join(lines[max(0, line_no - 4):line_no + 3])
                    if norm(quote) not in norm(window):
                        errors.append(f"{tag}: quote not found at {s.get('ref')}:{line_no}: \"{quote[:80]}\"")
                elif stype == "user":
                    if not s.get("accessed"):
                        errors.append(f"{tag}: date missing for information from the user")
                else:
                    errors.append(f"{tag}: unknown source type '{stype}'")
                cls = s.get("source_class")
                if cls is not None and cls not in SOURCE_CLASSES:
                    errors.append(f"{tag}: unknown source_class '{cls}'")
                elif cls is None and e.get("stack"):
                    errors.append(f"{tag}: source_class missing (required for stack facts)")
                pub = s.get("published")
                if pub:
                    try:
                        age = (today - date.fromisoformat(pub[:10])).days
                        if age > args.max_age_days:
                            warnings.append(f"{tag}: source published {pub}, {age} days old")
                    except ValueError:
                        warnings.append(f"{tag}: published date '{pub}' not in ISO format")
            st = e.get("stack")
            if st is not None:
                if not st.get("technology"):
                    errors.append(f"{eid}: stack.technology missing")
                if st.get("layer") not in LAYERS:
                    errors.append(f"{eid}: stack.layer '{st.get('layer')}' not one of {sorted(LAYERS)}")
                if st.get("signal") not in SIGNALS:
                    errors.append(f"{eid}: stack.signal '{st.get('signal')}' not one of {sorted(SIGNALS)}")
            if sources and all(s.get("aggregator") or s.get("source_class") in ("aggregator", "rumour") for s in sources):
                warnings.append(f"{eid}: only aggregator or forum sources, find a primary source")
            if e.get("confidence") == "low":
                warnings.append(f"{eid}: confidence low")
        if kind in ("fact", "inference") and e.get("relation") is not None:
            r = e["relation"]
            if not isinstance(r, dict) or not r.get("subject") or not r.get("object"):
                errors.append(f"{eid}: relation needs subject and object")
            elif r.get("predicate") not in PREDICATES:
                errors.append(f"{eid}: relation.predicate '{r.get('predicate')}' not one of {sorted(PREDICATES)}")
            if isinstance(r, dict) and r.get("date"):
                try:
                    date.fromisoformat(str(r["date"])[:10])
                except ValueError:
                    errors.append(f"{eid}: relation.date '{r['date']}' not an ISO date")
        if kind == "inference":
            based = e.get("based_on") or []
            if not based:
                errors.append(f"{eid}: inference without based_on")
            for b in based:
                if b not in entries:
                    errors.append(f"{eid}: based_on {b} not in ledger")
                elif entries[b].get("kind") == "hypothesis":
                    errors.append(f"{eid}: based_on {b} is a hypothesis, an inference must rest on facts or inferences")
            if e.get("sources"):
                errors.append(f"{eid}: an inference cites facts via based_on, not sources directly")
            if not e.get("reasoning"):
                errors.append(f"{eid}: reasoning missing")
        elif kind == "hypothesis":
            status = e.get("status", "open")
            if status not in ("open", "supported", "refuted"):
                errors.append(f"{eid}: status must be open, supported or refuted")
            if status != "open":
                by = e.get("by") or []
                if not by or any(b not in entries or entries[b].get("kind") == "hypothesis" for b in by):
                    errors.append(f"{eid}: status {status} needs 'by' with fact or inference ids")

    cov = base / "coverage.md"
    if not cov.exists():
        errors.append("coverage.md missing: log every source family as done, blocked (with reason) or not applicable")
    else:
        seen = {}
        for line in cov.read_text(encoding="utf-8").splitlines():
            m = COVERAGE_RE.match(line)
            if m:
                seen[m.group(1).upper()] = m.group(2).lower()
                if m.group(2).lower() == "blocked" and len(line.strip()) < 25:
                    warnings.append(f"coverage: family {m.group(1)} blocked without a reason")
        missing = [f for f in REQUIRED_FAMILIES if f not in seen]
        if missing:
            errors.append(f"coverage.md: families not logged: {', '.join(missing)} (do them, or log blocked/not applicable)")

    report = base / "report.md"
    cited = set()
    if report.exists():
        section = ""
        in_code = False
        rlines = report.read_text(encoding="utf-8").splitlines()
        sep = re.compile(r"\|?[\s:|-]+\|?")
        for n, raw in enumerate(rlines, 1):
            line = raw.strip()
            nxt = rlines[n].strip() if n < len(rlines) else ""
            if line.startswith("```"):
                in_code = not in_code
                continue
            if in_code or not line:
                continue
            if line.startswith("#"):
                section = line.lower()
                continue
            if sep.fullmatch(line) or (line.startswith("|") and nxt.startswith("|") and sep.fullmatch(nxt)):
                continue  # table separator or table header row
            ids = set()
            for b in BRACKET_RE.findall(line):
                ids.update(ID_RE.findall(b))
            for i in ids:
                if i not in entries:
                    errors.append(f"report:{n} cites {i}, which is not in the ledger")
                if i.startswith("H") and "hypothes" not in section:
                    errors.append(f"report:{n} cites hypothesis {i} outside the hypotheses section")
            cited |= ids
            if not ids and not line.startswith(("<!--", ">")) and len(line) > 3:
                if "limit" in section or "open question" in section or "scope" in section:
                    continue  # limits and open questions describe gaps, not findings
                errors.append(f"report:{n} content without a ledger id: \"{line[:80]}\"")
        for eid in entries:
            if eid not in cited:
                warnings.append(f"{eid}: in the ledger but not cited in the report")
        if not re.search(r"(?im)^##\s+at a glance\s*$", report.read_text(encoding="utf-8")):
            errors.append("report.md has no '## At a glance' section")
    else:
        warnings.append("no report.md yet, only the ledger was checked")

    for w in warnings:
        print(f"WARNING {w}")
    for e in errors:
        print(f"ERROR {e}")
    facts = sum(1 for e in entries.values() if e.get("kind") == "fact")
    print(f"{len(entries)} entries ({facts} facts), {len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
