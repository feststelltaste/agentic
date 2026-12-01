#!/usr/bin/env python3
"""Generate a stack map from the evidence ledger.

Usage:
    stack_map.py INTEL_DIR [--recent-days N] [--out FILE]

Reads INTEL_DIR/ledger.jsonl, takes every fact with a "stack" block, groups by
system, layer and technology, rates each entry by fixed rules and writes
INTEL_DIR/stack-map.md (or --out). Never edit the output by hand; change the
ledger and run the script again.

Rating (thresholds are own decisions, see the constants below):
  confirmed  a runs/builds-with fact from code, own-technical or product-docs, or customer-of from
             own-official, third-party-reference or procurement, with a recent source
  likely     hiring-for in >= 2 facts, or >= 2 distinct counting source classes, recent
  weak       anything else
  historic   newest source older than RECENT_DAYS, or newest signal is migrating-from

Standard library only.
"""
import argparse
import json
import sys
import urllib.parse
from collections import defaultdict
from datetime import date
from pathlib import Path

RECENT_DAYS = 730
STRONG_RUNS = {"code", "own-technical", "product-docs"}
STRONG_CUSTOMER = {"own-official", "third-party-reference", "procurement"}
NOT_COUNTING = {"aggregator", "rumour"}
LAYER_ORDER = ["frontend", "backend", "data", "integration", "infrastructure", "delivery",
               "observability", "security-identity", "ai-ml", "business-apps", "website", "other"]
STATUS_ORDER = {"confirmed": 0, "likely": 1, "weak": 2, "historic": 3}


def parse_date(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def origin(src):
    if src.get("type") == "file":
        return "file:" + src.get("ref", "")
    host = urllib.parse.urlsplit(src.get("ref", "")).netloc
    return host or src.get("ref", "")


def rate(facts, recent_days):
    today = date.today()
    dated = [(parse_date(s.get("published")), f) for f in facts for s in f["sources"]]
    dated = [(d, f) for d, f in dated if d]
    newest = max((d for d, _ in dated), default=None)
    recent = newest is not None and (today - newest).days <= recent_days
    if dated:
        newest_fact = max(dated, key=lambda x: x[0])[1]
        if newest_fact["stack"].get("signal") == "migrating-from":
            return "historic"
    if newest is not None and not recent:
        return "historic"
    # undated facts count as not recent for confirmed/likely
    for f in facts:
        sig = f["stack"].get("signal")
        for s in f["sources"]:
            d = parse_date(s.get("published"))
            fresh = d is not None and (today - d).days <= recent_days
            if not fresh:
                continue
            cls = s.get("source_class")
            if sig in ("runs", "builds-with") and cls in STRONG_RUNS:
                return "confirmed"
            if sig == "customer-of" and cls in STRONG_CUSTOMER and not s.get("aggregator"):
                return "confirmed"
    hiring = sum(1 for f in facts if f["stack"].get("signal") == "hiring-for")
    classes = {s.get("source_class") for f in facts for s in f["sources"]
               if s.get("source_class") not in NOT_COUNTING and not s.get("aggregator")}
    classes.discard(None)
    if recent and (hiring >= 2 or len(classes) >= 2):
        return "likely"
    return "weak"


def load_ledger(path: Path):
    """Return (entries in file order, problems)."""
    entries, problems = [], []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            problems.append(f"ledger:{n} not valid JSON")
    return entries, problems


def collect(entries, recent_days=RECENT_DAYS):
    """Group stack facts and rate them. Returns ({system: [row, ...]}, problems)."""
    groups = defaultdict(list)
    problems = []
    for e in entries:
        st = e.get("stack")
        if e.get("kind") != "fact" or not st:
            continue
        if not st.get("technology") or not st.get("layer"):
            problems.append(f"{e.get('id')}: stack block needs technology and layer")
            continue
        e.setdefault("sources", [])
        key = (st.get("system") or "unspecified", st["layer"], st["technology"].strip())
        groups[key].append(e)

    # spelling check: same technology in different case or spacing
    names = defaultdict(set)
    for _, _, tech in groups:
        names[tech.lower().replace(" ", "").replace("-", "")].add(tech)
    for variants in names.values():
        if len(variants) > 1:
            problems.append("inconsistent spelling: " + ", ".join(sorted(variants)))

    rows = defaultdict(list)
    for (system, layer, tech), facts in groups.items():
        dates = [parse_date(s.get("published")) for f in facts for s in f["sources"]]
        dates = [d for d in dates if d]
        rows[system].append({
            "layer": layer, "tech": tech, "status": rate(facts, recent_days),
            "signals": sorted({f["stack"].get("signal", "?") for f in facts}),
            "classes": sorted({s.get("source_class") or "?" for f in facts for s in f["sources"]}),
            "facts": len(facts),
            "origins": len({origin(s) for f in facts for s in f["sources"]}),
            "first": min(dates).isoformat() if dates else "undated",
            "last": max(dates).isoformat() if dates else "undated",
            "dates": sorted(d.isoformat() for d in dates),
            "versions": sorted({f["stack"]["version"] for f in facts if f["stack"].get("version")}),
            "ids": sorted((f["id"] for f in facts), key=lambda i: int(i[1:]) if i[1:].isdigit() else 0),
        })
    order = {l: i for i, l in enumerate(LAYER_ORDER)}
    for system in rows:
        rows[system].sort(key=lambda r: (order.get(r["layer"], 99), STATUS_ORDER[r["status"]], r["tech"].lower()))
    return rows, problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("intel_dir")
    ap.add_argument("--recent-days", type=int, default=RECENT_DAYS)
    ap.add_argument("--out")
    args = ap.parse_args()
    base = Path(args.intel_dir)
    ledger = base / "ledger.jsonl"
    if not ledger.exists():
        print(f"no ledger at {ledger}", file=sys.stderr)
        return 1
    entries, problems = load_ledger(ledger)
    rows, more = collect(entries, args.recent_days)
    problems += more
    groups = rows

    out = ["# Stack map", "",
           f"Generated by stack_map.py from ledger.jsonl on {date.today().isoformat()}. Do not edit by hand.",
           f"Ratings: confirmed, likely, weak, historic (recent = source within {args.recent_days} days). "
           "Lists what was found, not everything that exists.", ""]
    for system in sorted(rows):
        out += [f"## System: {system}", "",
                "| Layer | Technology | Status | Signals | Source classes | Facts | Origins | First seen | Last seen | Versions | Evidence |",
                "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in rows[system]:
            out.append("| {layer} | {tech} | {status} | {sig} | {cls} | {facts} | {origins} | {first} | {last} | {ver} | [{ids}] |".format(
                layer=r["layer"], tech=r["tech"], status=r["status"], sig=", ".join(r["signals"]),
                cls=", ".join(r["classes"]), facts=r["facts"], origins=r["origins"], first=r["first"],
                last=r["last"], ver=", ".join(r["versions"]) or "", ids=", ".join(r["ids"])))
        out.append("")
    if not groups:
        out.append("No stack facts in the ledger yet.")

    target = Path(args.out) if args.out else base / "stack-map.md"
    target.write_text("\n".join(out) + "\n", encoding="utf-8")
    for p in problems:
        print(f"WARNING {p}")
    print(f"{sum(len(v) for v in rows.values())} stack entries in {len(rows)} system(s) -> {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
