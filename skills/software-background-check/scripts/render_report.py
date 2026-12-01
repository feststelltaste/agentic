#!/usr/bin/env python3
"""Render the background check as one self-contained HTML page.

Usage:
    render_report.py INTEL_DIR [--out FILE] [--recent-days N]

Reads ledger.jsonl and report.md from INTEL_DIR and writes INTEL_DIR/report.html
(or --out). The page has, in this order:

  1. At a glance: the "At a glance" section of report.md and key figures
  2. Entities: a graph of the relations in the ledger (product, manufacturer,
     operator, owners), each edge with its date and evidence
  3. Stack overview: per system and layer, each technology as a chip marked
     confirmed, likely, weak or historic (same rules as stack_map.py)
  4. Timeline: when each technology and each relation was seen
  5. Evidence profile: facts per source class, hypotheses and their status
  6. The full report (report.md) and the stack table
  7. Evidence appendix: every ledger entry with quote, source and snapshot

Every citation in the text is a source chip labelled with where it leads (the
site name, never the bare ID). Clicking it opens the original source (the local
file for code, the appendix entry for inferences). Hovering, focusing or, on a
touch screen, tapping shows a preview card with the statement, the quote, the
site, the dates and the kind of source. Neighbouring citations to the same page
are merged into one chip with a count. Snapshot links appear only when the page
is opened from disk, so a page published online has no dead local links.
Nothing is loaded from the network. Standard library only.
"""
import argparse
import html
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stack_map import RECENT_DAYS, collect, load_ledger, parse_date  # noqa: E402

STATUS = [  # order = strength; glyph + label carry the meaning, colour supports it
    ("confirmed", "●", "confirmed"),
    ("likely", "◑", "likely"),
    ("weak", "○", "weak"),
    ("historic", "×", "historic"),
]
LAYER_LABEL = {
    "frontend": "Frontend", "backend": "Backend", "data": "Data", "integration": "Integration",
    "infrastructure": "Infrastructure", "delivery": "Delivery", "observability": "Observability",
    "security-identity": "Security and identity", "ai-ml": "AI and ML", "business-apps": "Business apps",
    "website": "Website", "other": "Other",
}
ONE = r"\[(?:[CIH]\d+)(?:\s*,\s*[CIH]\d+)*\](?!\()"
CITE_RE = re.compile(ONE + r"(?:\s*" + ONE + r")*")  # a run of citations, merged into chips
CLASS_CSS = {
    "register": "reg", "own-official": "own", "own-technical": "own", "product-docs": "own", "code": "own",
    "footprint": "own", "job-required": "job", "job-optional": "job", "third-party-reference": "ext",
    "procurement": "ext", "review-portal": "rev", "aggregator": "agg", "rumour": "agg",
}
E = html.escape


# ---------------------------------------------------------------- evidence links

def primary_link(entry):
    """Where a click on the citation goes: the original source if there is one."""
    for s in entry.get("sources") or []:
        ref = s.get("ref", "")
        if s.get("type") in ("url", "register") and ref.startswith(("http://", "https://")):
            return ref, True
        if s.get("type") == "file" and ref:
            return ref, False
    return f"#ev-{entry['id']}", False


def short_host(ref):
    """A short label for where a source lives: the site name."""
    if ref.startswith("dns://"):
        return "DNS lookup"
    m = re.match(r"https?://([^/]+)(/.*)?", ref)
    if not m:
        return Path(ref).name or "source"
    host = re.sub(r"^www\.", "", m.group(1))
    if host == "web.archive.org":
        inner = re.search(r"/web/\d+[a-z_]*/https?://(?:www\.)?([^/]+)", ref)
        return "archive: " + (inner.group(1) if inner else "page")
    return host


def chip_label(entry):
    s = (entry.get("sources") or [{}])[0]
    ref = s.get("ref", "")
    if s.get("type") == "file":
        return "code: " + Path(ref).name
    return short_host(ref) if ref else "source"


def cite(ids, ev):
    """Source chips for a run of IDs: same page, one chip; the ID stays in the preview."""
    groups, order = {}, []
    for i in dict.fromkeys(ids):
        e = ev.get(i)
        if not e:
            key = ("missing", i)
        elif e.get("kind") == "fact":
            key = ("fact", primary_link(e)[0])
        else:
            key = (e.get("kind"), i)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(i)
    out = []
    for key in order:
        members = groups[key]
        e = ev.get(members[0])
        if key[0] == "missing":
            out.append('<span class="cite missing" title="not in the ledger">?</span>')
        elif key[0] == "fact":
            href, external = primary_link(e)
            target = ' target="_blank" rel="noopener noreferrer"' if external else ""
            cls = CLASS_CSS.get(((e.get("sources") or [{}])[0]).get("source_class"), "own")
            if any(s.get("aggregator") for m in members for s in ev[m].get("sources") or []):
                cls = "agg"
            n = f'<span class="n">{len(members)}</span>' if len(members) > 1 else ""
            out.append(f'<a class="cite {cls}" href="{E(href)}" data-ev="{E(",".join(members))}"{target}>{E(chip_label(e))}{n}</a>')
        elif key[0] == "inference":
            out.append(f'<a class="cite inf" href="#ev-{E(members[0])}" data-ev="{E(members[0])}">inference</a>')
        else:
            out.append(f'<a class="cite inf" href="#profile" data-ev="{E(members[0])}">hypothesis</a>')
    return '<span class="cites">' + "".join(out) + "</span>"


# ---------------------------------------------------------------- markdown

def inline(text, ev):
    parts, last = [], 0
    for m in CITE_RE.finditer(text):
        parts.append(("t", text[last:m.start()]))
        parts.append(("c", re.findall(r"[CIH]\d+", m.group(0))))
        last = m.end()
    parts.append(("t", text[last:]))
    out = []
    for kind, val in parts:
        if kind == "c":
            out.append(cite(val, ev))
            continue
        t = E(val)
        t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
        t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
        t = re.sub(r"(?<![\w*])\*([^*]+)\*(?![\w*])", r"<em>\1</em>", t)
        t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
                   r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>', t)
        out.append(t)
    return "".join(out)


def md_to_html(md, ev):
    lines = md.splitlines()
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1
            continue
        if s.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            out.append("<pre><code>" + E("\n".join(lines[i + 1:j])) + "</code></pre>")
            i = j + 1
            continue
        m = re.match(r"(#{1,6})\s+(.*)", s)
        if m:
            lvl = min(len(m.group(1)) + 1, 6)
            out.append(f"<h{lvl}>{inline(m.group(2), ev)}</h{lvl}>")
            i += 1
            continue
        if s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            cells = [[c.strip() for c in r.strip("|").split("|")] for r in rows]
            head, body = cells[0], cells[1:]
            if body and all(re.fullmatch(r":?-+:?", c) for c in body[0]):
                body = body[1:]
            t = ['<div class="tablewrap"><table><thead><tr>']
            t += [f"<th>{inline(c, ev)}</th>" for c in head]
            t.append("</tr></thead><tbody>")
            for r in body:
                t.append("<tr>" + "".join(f"<td>{inline(c, ev)}</td>" for c in r) + "</tr>")
            t.append("</tbody></table></div>")
            out.append("".join(t))
            continue
        if re.match(r"([-*]|\d+\.)\s+", s):
            ordered = bool(re.match(r"\d+\.", s))
            items = []
            while i < len(lines) and re.match(r"\s*([-*]|\d+\.)\s+", lines[i]):
                items.append(re.sub(r"^\s*([-*]|\d+\.)\s+", "", lines[i]))
                i += 1
                while i < len(lines) and lines[i].startswith("  ") and lines[i].strip() \
                        and not re.match(r"\s*([-*]|\d+\.)\s+", lines[i]):
                    items[-1] += " " + lines[i].strip()
                    i += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{inline(x, ev)}</li>" for x in items) + f"</{tag}>")
            continue
        para = [s]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"(#|\||```|[-*]\s|\d+\.\s)", lines[i].strip()):
            para.append(lines[i].strip())
            i += 1
        out.append(f"<p>{inline(' '.join(para), ev)}</p>")
    return "\n".join(out)


def split_sections(md):
    """Return (title, at_a_glance_md, rest_md)."""
    title, glance, rest, cur = None, [], [], None
    for line in md.splitlines():
        m = re.match(r"#\s+(.*)", line)
        if m and title is None:
            title = m.group(1).strip()
            continue
        h2 = re.match(r"##\s+(.*)", line)
        if h2:
            cur = "glance" if "at a glance" in h2.group(1).lower() else "rest"
            if cur == "glance":
                continue
        (glance if cur == "glance" else rest).append(line)
    return title, "\n".join(glance).strip(), "\n".join(rest).strip()


# ---------------------------------------------------------------- figures

def tiles(entries, rows):
    facts = [e for e in entries if e.get("kind") == "fact"]
    origins = {s.get("ref") for e in facts for s in e.get("sources") or []}
    counts = Counter(r["status"] for rs in rows.values() for r in rs)
    dates = [parse_date(s.get("published")) for e in facts for s in e.get("sources") or []]
    dates = [d for d in dates if d]
    items = [
        (str(len(facts)), "facts with a quote"),
        (str(len(origins)), "distinct sources"),
        (str(counts.get("confirmed", 0)), "technologies confirmed"),
        (str(counts.get("likely", 0)), "technologies likely"),
        (max(dates).isoformat() if dates else "none", "newest dated source"),
    ]
    return '<div class="tiles">' + "".join(
        f'<div class="tile"><div class="tile-v">{E(v)}</div><div class="tile-l">{E(l)}</div></div>' for v, l in items
    ) + "</div>"


def entity_graph(entries, ev):
    rels = [e for e in entries if e.get("kind") in ("fact", "inference") and e.get("relation")]
    if not rels:
        return '<p class="muted">No relations in the ledger yet (add a <code>relation</code> block to facts about makers, operators and owners).</p>'
    edges = []
    for e in rels:
        r = e["relation"]
        a, b = r.get("subject", "?"), r.get("object", "?")
        edges.append((a, b, r.get("predicate", ""), r.get("date", ""), r.get("share", ""), e["id"]))
    nodes = []
    for a, b, *_ in edges:
        for n in (a, b):
            if n not in nodes:
                nodes.append(n)
    succ = defaultdict(list)
    for a, b, *_ in edges:
        succ[a].append(b)
    level = {n: 0 for n in nodes}
    for _ in range(len(nodes)):  # longest path, bounded so cycles cannot loop forever
        changed = False
        for a, b, *_ in edges:
            if level[b] < level[a] + 1 and level[a] + 1 < len(nodes):
                level[b] = level[a] + 1
                changed = True
        if not changed:
            break
    cols = defaultdict(list)
    for n in nodes:
        cols[level[n]].append(n)
    longest_label = max(len(f"{pr} {sh} · {dt} [{i}]") for _, _, pr, dt, sh, i in edges)
    widest_node = max(min(220, max(90, 7.2 * len(n) + 24)) for n in nodes)
    col_w, row_h, box_h = int(widest_node + max(60, 6.6 * longest_label + 30)), 74, 36
    pos = {}
    for lv, ns in cols.items():
        for k, n in enumerate(ns):
            w = min(220, max(90, 7.2 * len(n) + 24))
            pos[n] = (24 + lv * col_w, 30 + k * row_h, w)
    W = 24 + (max(cols) + 1) * col_w
    H = 30 + max(len(v) for v in cols.values()) * row_h + 10
    svg = [f'<svg class="graph" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Relations between product, companies and owners">',
           '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
           '<path d="M0,0 L10,5 L0,10 z" class="arrowhead"/></marker></defs>']
    for a, b, pred, dt, share, eid in edges:
        x1, y1, w1 = pos[a]
        x2, y2, _ = pos[b]
        sx, sy, tx, ty = x1 + w1, y1 + box_h / 2, x2 - 4, y2 + box_h / 2
        if x2 <= x1:  # same column or backwards: route below
            sx, tx = x1 + w1 / 2, x2 + 10
            sy, ty = y1 + box_h, y2 + box_h
        mx = (sx + tx) / 2
        label = pred + (f" {share}" if share else "") + (f" · {dt}" if dt else "")
        href, external = primary_link(ev[eid])
        tgt = ' target="_blank" rel="noopener noreferrer"' if external else ""
        svg.append(f'<path class="edge" d="M{sx:.0f},{sy:.0f} C{mx:.0f},{sy:.0f} {mx:.0f},{ty:.0f} {tx:.0f},{ty:.0f}" marker-end="url(#arr)"/>')
        svg.append(f'<a href="{E(href)}"{tgt} class="cite-svg" data-ev="{E(eid)}"><text class="edge-label" x="{mx:.0f}" y="{(sy + ty) / 2 - 6:.0f}" text-anchor="middle">{E(label)} ↗</text></a>')
    for n, (x, y, w) in pos.items():
        svg.append(f'<g class="node"><rect x="{x}" y="{y}" width="{w:.0f}" height="{box_h}" rx="6"/>'
                   f'<text x="{x + w / 2:.0f}" y="{y + box_h / 2 + 5:.0f}" text-anchor="middle">{E(n)}</text></g>')
    svg.append("</svg>")
    return '<div class="scroll">' + "".join(svg) + "</div>"


def legend():
    return '<div class="legend">' + "".join(
        f'<span class="lg"><span class="glyph st-{k}">{g}</span>{E(l)}</span>' for k, g, l in STATUS
    ) + '<span class="lg muted">rules: confirmed = code, own technical or product docs, or a named customer relation; likely = two postings or two source classes; weak = everything else; historic = older than two years or migrated away</span></div>'


def stack_overview(rows, ev):
    if not rows:
        return '<p class="muted">No stack facts in the ledger yet.</p>'
    out = [legend()]
    for system in sorted(rows):
        out.append(f'<h3>System: {E(system)}</h3><div class="layers">')
        by_layer = defaultdict(list)
        for r in rows[system]:
            by_layer[r["layer"]].append(r)
        for layer, rs in by_layer.items():
            chips = []
            for r in rs:
                glyph = dict((k, g) for k, g, _ in STATUS)[r["status"]]
                ver = f' <span class="ver">{E(", ".join(r["versions"]))}</span>' if r["versions"] else ""
                tip = (f'{r["tech"]}: {r["status"]}. Signals: {", ".join(r["signals"])}. '
                       f'Sources: {", ".join(r["classes"])}. Seen {r["first"]} to {r["last"]}.')
                chips.append(f'<span class="chip st-{r["status"]}" data-tip="{E(tip)}" tabindex="0">'
                             f'<span class="glyph st-{r["status"]}">{glyph}</span>{E(r["tech"])}{ver}'
                             f'{cite(r["ids"], ev)}</span>')
            out.append(f'<div class="layer"><div class="layer-name">{E(LAYER_LABEL.get(layer, layer))}</div>'
                       f'<div class="chips">{"".join(chips)}</div></div>')
        out.append("</div>")
    return "".join(out)


def timeline(rows, entries, ev):
    items = []
    for system in sorted(rows):
        for r in rows[system]:
            ds = [parse_date(d) for d in r["dates"]]
            ds = [d for d in ds if d]
            if ds:
                items.append((f'{r["tech"]}' + (f' ({system})' if len(rows) > 1 else ""), r["status"], ds, r["ids"]))
    events = []
    for e in entries:
        rel = e.get("relation")
        if rel and parse_date(rel.get("date")):
            events.append((parse_date(rel["date"]), f'{rel.get("subject")} {rel.get("predicate")} {rel.get("object")}', e["id"]))
    if not items and not events:
        return '<p class="muted">No dated sources yet. Add <code>published</code> dates to the sources.</p>'
    all_d = [d for _, _, ds, _ in items for d in ds] + [d for d, _, _ in events]
    lo, hi = min(all_d), max(max(all_d), date.today())
    lo = date(lo.year, 1, 1)
    hi = date(hi.year + 1, 1, 1)
    span = (hi - lo).days or 1
    left, width, row_h = 190, 620, 22
    top = 34 + (row_h + 6 if events else 0)
    H = top + len(items) * row_h + 16
    W = left + width + 20
    x = lambda d: left + (d - lo).days / span * width  # noqa: E731
    svg = [f'<svg class="timeline" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="When technologies and relations were seen">']
    for yr in range(lo.year, hi.year + 1):
        xx = x(date(yr, 1, 1))
        svg.append(f'<line class="grid" x1="{xx:.1f}" y1="20" x2="{xx:.1f}" y2="{H - 8}"/>')
        if yr < hi.year:
            svg.append(f'<text class="axis" x="{xx + 4:.1f}" y="14">{yr}</text>')
    tx = x(date.today())
    svg.append(f'<line class="today" x1="{tx:.1f}" y1="20" x2="{tx:.1f}" y2="{H - 8}"/><text class="axis" x="{tx - 4:.1f}" y="{H - 2}" text-anchor="end">today</text>')
    if events:
        y = 34
        svg.append(f'<text class="rowlabel" x="{left - 10}" y="{y + 4}" text-anchor="end">Ownership and relations</text>')
        for d, label, eid in events:
            href, external = primary_link(ev[eid])
            tgt = ' target="_blank" rel="noopener noreferrer"' if external else ""
            svg.append(f'<a href="{E(href)}"{tgt} class="cite-svg" data-ev="{E(eid)}"><path class="event" d="M{x(d):.1f},{y - 7} l6,7 l-6,7 l-6,-7 z"/>'
                       f'<rect class="hit" x="{x(d) - 9:.1f}" y="{y - 10}" width="18" height="20"/></a>')
    for k, (label, status, ds, ids) in enumerate(items):
        y = top + k * row_h + 8
        svg.append(f'<text class="rowlabel" x="{left - 10}" y="{y + 4}" text-anchor="end">{E(label[:28])}</text>')
        x1, x2 = x(min(ds)), x(max(ds))
        svg.append(f'<line class="span st-{status}" x1="{x1:.1f}" y1="{y}" x2="{max(x2, x1 + 0.1):.1f}" y2="{y}"/>')
        tip = f"{label}: {status}, seen {min(ds).isoformat()} to {max(ds).isoformat()}, evidence {', '.join(ids)}"
        for d in ds:
            svg.append(f'<circle class="dot st-{status}" cx="{x(d):.1f}" cy="{y}" r="4.5"/>')
        svg.append(f'<rect class="hit" x="{left}" y="{y - 9}" width="{width}" height="18" data-tip="{E(tip)}"/>')
    svg.append("</svg>")
    return legend() + '<div class="scroll">' + "".join(svg) + "</div>"


def evidence_profile(entries, ev):
    facts = [e for e in entries if e.get("kind") == "fact"]
    c = Counter()
    for e in facts:
        for cls in {s.get("source_class") or "unclassified" for s in e.get("sources") or []}:
            c[cls] += 1
    out = []
    if c:
        mx = max(c.values())
        out.append('<div class="bars" role="img" aria-label="Facts per source class">')
        for cls, n in c.most_common():
            out.append(f'<div class="bar-row" data-tip="{E(cls)}: {n} facts"><span class="bar-l">{E(cls)}</span>'
                       f'<span class="bar-track"><span class="bar" style="width:{n / mx * 100:.1f}%"></span></span>'
                       f'<span class="bar-v">{n}</span></div>')
        out.append("</div>")
    hyps = [e for e in entries if e.get("kind") == "hypothesis"]
    if hyps:
        out.append('<h3>Hypotheses</h3><ul class="hyps">')
        for h in hyps:
            st = h.get("status", "open")
            by = cite(h.get("by") or [], ev) if h.get("by") else ""
            out.append(f'<li><span class="hyp hyp-{E(st)}">{E(st)}</span> <span id="ev-{E(h["id"])}"></span>{E(h.get("statement", ""))} {by}</li>')
        out.append("</ul>")
    return "".join(out) or '<p class="muted">No facts yet.</p>'


def stack_table(rows, ev):
    if not rows:
        return ""
    t = ['<div class="tablewrap"><table><thead><tr><th>System</th><th>Layer</th><th>Technology</th><th>Status</th>'
         '<th>Signals</th><th>Source classes</th><th>First seen</th><th>Last seen</th><th>Versions</th><th>Evidence</th></tr></thead><tbody>']
    for system in sorted(rows):
        for r in rows[system]:
            t.append(f'<tr><td>{E(system)}</td><td>{E(r["layer"])}</td><td>{E(r["tech"])}</td><td>{E(r["status"])}</td>'
                     f'<td>{E(", ".join(r["signals"]))}</td><td>{E(", ".join(r["classes"]))}</td><td>{E(r["first"])}</td>'
                     f'<td>{E(r["last"])}</td><td>{E(", ".join(r["versions"]))}</td><td>{cite(r["ids"], ev)}</td></tr>')
    t.append("</tbody></table></div>")
    return "".join(t)


def appendix(entries, ev):
    out = ['<dl class="evidence">']
    for e in entries:
        if e.get("kind") == "hypothesis" or not e.get("id"):
            continue
        out.append(f'<dt id="ev-{E(e["id"])}"><span class="evid">{E(e["id"])}</span> {E(e.get("statement", ""))}'
                   f' <span class="muted">({E(e.get("kind", ""))}, confidence {E(e.get("confidence", "n/a"))})</span></dt><dd>')
        if e.get("kind") == "inference":
            out.append(f'<p>Based on {cite(e.get("based_on") or [], ev)}. {E(e.get("reasoning", ""))}</p>')
        for s in e.get("sources") or []:
            ref = s.get("ref", "")
            link = (f'<a href="{E(ref)}" target="_blank" rel="noopener noreferrer">{E(ref)}</a>'
                    if ref.startswith(("http://", "https://")) else
                    f'<a href="{E(ref)}">{E(ref)}</a>' if s.get("type") == "file" else E(ref))
            line = f':{s["line"]}' if s.get("line") else ""
            snap = f' · <a href="{E(s["snapshot"])}">snapshot</a>' if s.get("snapshot") else ""
            meta = " · ".join(x for x in [s.get("source_class", ""), f'published {s["published"]}' if s.get("published") else "",
                                                 f'accessed {s["accessed"]}' if s.get("accessed") else ""] if x)
            out.append(f'<blockquote>{E(s.get("quote", ""))}</blockquote><p class="src">{link}{E(line)}{snap}'
                       f'<br><span class="muted">{E(meta)}</span></p>')
        out.append("</dd>")
    out.append("</dl>")
    return "".join(out)


# ---------------------------------------------------------------- page

CSS = """
:root{color-scheme:light;--surface:#ffffff;--surface-2:#f6f6f6;--text:#191919;--text-2:#666666;--line:#e3e3e3;
--accent:#1757ac;--st-confirmed:#1757ac;--st-likely:#338ced;--st-weak:#84b9f3;--st-historic:#9c9c9c;--bar:#257de0;
--event:#f47230;--today:#ec4647;--c-own:#1c5fb8;--c-job:#8a4fb8;--c-reg:#0b7a5a;--c-ext:#b4540a;--c-rev:#a6285a;--c-agg:#6b7280}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark;--surface:#191919;--surface-2:#232323;
--text:#efefef;--text-2:#9c9c9c;--line:#383838;--accent:#9dc8f7;--st-confirmed:#b6d5f8;--st-likely:#519ced;--st-weak:#1b64be;
--st-historic:#666666;--bar:#338ced;--event:#e76624;--today:#eb6263;--c-own:#7fb0f5;--c-job:#c39bea;--c-reg:#59d1a6;--c-ext:#f0a35e;--c-rev:#ef86ae;--c-agg:#9ca3af}}
:root[data-theme="dark"]{color-scheme:dark;--surface:#191919;--surface-2:#232323;--text:#efefef;--text-2:#9c9c9c;--line:#383838;
--accent:#9dc8f7;--st-confirmed:#b6d5f8;--st-likely:#519ced;--st-weak:#1b64be;--st-historic:#666666;--bar:#338ced;--event:#e76624;--today:#eb6263;--c-own:#7fb0f5;--c-job:#c39bea;--c-reg:#59d1a6;--c-ext:#f0a35e;--c-rev:#ef86ae;--c-agg:#9ca3af}
*{box-sizing:border-box}body{margin:0;background:var(--surface);color:var(--text);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1100px;margin:0 auto;padding:24px 16px 64px}h1{font-size:28px;margin:0 0 4px}h2{font-size:20px;margin:40px 0 12px;
padding-top:12px;border-top:1px solid var(--line)}h3{font-size:16px;margin:20px 0 8px}.muted{color:var(--text-2)}
nav{display:flex;flex-wrap:wrap;gap:6px 14px;margin:12px 0 0;font-size:14px}a{color:var(--accent)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:16px 0}
.tile{border:1px solid var(--line);border-radius:8px;padding:10px 12px}.tile-v{font-size:24px;font-weight:650}.tile-l{font-size:13px;color:var(--text-2)}
.glance{border-left:3px solid var(--accent);padding:4px 0 4px 14px}
.cites{display:inline-flex;flex-wrap:wrap;gap:4px;vertical-align:baseline;margin-left:3px}
.cite{--c:var(--c-own);display:inline-flex;align-items:center;gap:4px;font-size:11.5px;font-weight:500;line-height:1;padding:4px 8px;border:1px solid color-mix(in srgb,var(--c) 45%,transparent);
background:color-mix(in srgb,var(--c) 10%,transparent);border-radius:999px;text-decoration:none;color:var(--c);white-space:nowrap}
.cite::after{content:"\2197";font-size:10px;opacity:.7}.cite.inf::after{content:"\24D8"}
.cite:hover,.cite:focus-visible{background:color-mix(in srgb,var(--c) 22%,transparent);outline:none}
.cite .n{background:var(--c);color:var(--surface);border-radius:999px;font-size:10px;padding:1px 5px}
.cite.own{--c:var(--c-own)}.cite.job{--c:var(--c-job)}.cite.reg{--c:var(--c-reg)}.cite.ext{--c:var(--c-ext)}.cite.rev{--c:var(--c-rev)}
.cite.agg{--c:var(--c-agg)}.cite.inf{--c:var(--text)}.cite.missing{--c:var(--today)}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:13px;margin:6px 0 10px}.lg{display:inline-flex;align-items:center;gap:5px}
.glyph{font-size:14px;line-height:1}.glyph.st-confirmed{color:var(--st-confirmed)}.glyph.st-likely{color:var(--st-likely)}
.glyph.st-weak{color:var(--st-weak)}.glyph.st-historic{color:var(--st-historic)}
.layers{display:grid;gap:8px}.layer{display:grid;grid-template-columns:170px 1fr;gap:12px;align-items:start;padding:8px 0;border-bottom:1px solid var(--line)}
.layer-name{font-weight:600;font-size:14px;padding-top:4px}.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{display:inline-flex;align-items:center;gap:6px;padding:4px 8px;border:1.5px solid var(--line);border-radius:6px;font-size:14px;background:var(--surface)}
.chip.st-confirmed{border-color:var(--st-confirmed)}.chip.st-likely{border-color:var(--st-likely)}.chip.st-weak{border-style:dashed;border-color:var(--st-weak)}
.chip.st-historic{border-style:dotted;color:var(--text-2)}.ver{color:var(--text-2);font-size:12px}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}svg{font:12px system-ui,sans-serif;max-width:none}
.node rect{fill:var(--surface);stroke:var(--text-2);stroke-width:1.2}.node text{fill:var(--text);font-size:13px}
.edge{fill:none;stroke:var(--text-2);stroke-width:1.5}.arrowhead{fill:var(--text-2)}.edge-label{fill:var(--accent);font-size:11px}
.grid{stroke:var(--line);stroke-width:1}.axis{fill:var(--text-2);font-size:11px}.today{stroke:var(--today);stroke-width:1;stroke-dasharray:3 3}
.rowlabel{fill:var(--text);font-size:12px}.span{stroke-width:2;stroke-linecap:round}.span.st-confirmed{stroke:var(--st-confirmed)}
.span.st-likely{stroke:var(--st-likely)}.span.st-weak{stroke:var(--st-weak)}.span.st-historic{stroke:var(--st-historic)}
.dot{stroke:var(--surface);stroke-width:2}.dot.st-confirmed{fill:var(--st-confirmed)}.dot.st-likely{fill:var(--st-likely)}
.dot.st-weak{fill:var(--st-weak)}.dot.st-historic{fill:var(--st-historic)}.event{fill:var(--event);stroke:var(--surface);stroke-width:2}
.hit{fill:transparent;cursor:default}
.bars{display:grid;gap:6px;max-width:640px}.bar-row{display:grid;grid-template-columns:170px 1fr 36px;gap:10px;align-items:center;font-size:13px}
.bar-track{height:10px}.bar{display:block;height:10px;background:var(--bar);border-radius:0 4px 4px 0}.bar-v{text-align:right;font-variant-numeric:tabular-nums}
.hyps{list-style:none;padding:0}.hyps li{margin:6px 0}.hyp{display:inline-block;font-size:12px;font-weight:600;padding:1px 6px;border-radius:4px;border:1px solid var(--line)}
.hyp-supported{border-color:var(--st-confirmed)}.hyp-refuted{border-color:var(--today)}
.tablewrap{overflow-x:auto}table{border-collapse:collapse;font-size:13px;width:100%}th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{font-weight:600}code{font-size:13px;background:var(--surface-2);padding:1px 4px;border-radius:3px}pre{background:var(--surface-2);padding:10px;overflow:auto}
.evidence dt{font-weight:600;margin-top:18px}.evidence dd{margin:4px 0 0 0}.evid{display:inline-block;min-width:36px;color:var(--accent)}
blockquote{margin:6px 0;padding:4px 12px;border-left:3px solid var(--line);font-style:italic}.src{margin:2px 0 8px;font-size:13px;word-break:break-all}
:target{background:var(--surface-2)}
#pop{position:fixed;z-index:10;max-width:420px;background:var(--surface);color:var(--text);border:1px solid var(--line);border-radius:8px;
box-shadow:0 6px 24px rgba(0,0,0,.18);padding:10px 12px;font-size:13px;display:none}#pop .q{font-style:italic;margin:6px 0;border-left:3px solid var(--line);padding-left:8px}
#pop .links{display:flex;gap:12px;margin-top:6px}#pop .m{color:var(--text-2)}#pop .it{padding:8px 0;border-top:1px solid var(--line)}#pop .it:first-child{border-top:0;padding-top:0}
#pop{max-height:70vh;overflow:auto;border-radius:10px}#pop .warn{color:var(--today);font-size:12px}
@media (max-width:640px){.layer{grid-template-columns:1fr}.bar-row{grid-template-columns:110px 1fr 30px}}
@media print{nav,#pop{display:none}h2{break-after:avoid}.chip,.tile{break-inside:avoid}}
"""

JS = r"""
const EV = JSON.parse(document.getElementById('evidence-data').textContent);
const pop = document.getElementById('pop');
const touch = window.matchMedia && matchMedia('(hover: none)').matches;
const local = location.protocol === 'file:';
function esc(s){return String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
function srcHtml(s, id, e){
  const ref = s.ref||''; const isUrl = /^https?:\/\//.test(ref);
  let host = ref; try{ if(isUrl) host = new URL(ref).hostname.replace(/^www\./,''); }catch(err){}
  const links = [];
  if(isUrl) links.push(`<a href="${esc(ref)}" target="_blank" rel="noopener noreferrer">Open source ↗</a>`);
  else if(s.type==='file' && local) links.push(`<a href="${esc(ref)}">Open file${s.line?':'+esc(s.line):''}</a>`);
  if(s.snapshot && local) links.push(`<a href="${esc(s.snapshot)}">Local snapshot</a>`);
  const meta = [host, s.source_class, s.published?'source from '+s.published:'', s.accessed?'read '+String(s.accessed).slice(0,10):'', id].filter(Boolean).join(' · ');
  let warn = '';
  if(s.aggregator || s.source_class==='aggregator' || s.source_class==='rumour') warn += '<div class="warn">Only a lead: aggregators and forums are not primary sources.</div>';
  if(e && e.confidence==='low') warn += '<div class="warn">Low confidence.</div>';
  return `<div class="q">${esc(s.quote)}</div><div class="m">${esc(meta)}</div>${warn}<div class="links">${links.join('')}</div>`;
}
function itemHtml(id){
  const e = EV[id]; if(!e) return `<div class="it">${esc(id)} is not in the ledger</div>`;
  let h = `<div class="it"><div><strong>${esc(e.statement)}</strong></div>`;
  if(e.kind==='inference'){
    h += `<div class="m">Inference: ${esc(e.reasoning||'')}</div>`;
    for(const b of (e.based_on||[])){ const f = EV[b]; if(f){ h += `<div style="margin-top:6px">${esc(f.statement)}</div>`; for(const s of (f.sources||[])) h += srcHtml(s, b, f);} }
  } else { for(const s of (e.sources||[])) h += srcHtml(s, id, e); }
  h += `<div class="links"><a href="#ev-${esc(id)}">Evidence entry</a></div>`;
  return h + '</div>';
}
function popHtml(ids){ return String(ids).split(',').map(itemHtml).join(''); }
let hideT = null, cur = null;
function show(el, html){
  clearTimeout(hideT); cur = el; pop.innerHTML = html; pop.style.display='block';
  const r = el.getBoundingClientRect(); const pw = pop.offsetWidth, ph = pop.offsetHeight;
  let x = Math.min(window.innerWidth - pw - 8, Math.max(8, r.left)); let y = r.bottom + 6;
  if(y + ph > window.innerHeight - 8) y = Math.max(8, r.top - ph - 6);
  pop.style.left = x+'px'; pop.style.top = y+'px';
}
function hideNow(){ pop.style.display='none'; cur = null; }
function hideSoon(){ hideT = setTimeout(hideNow, 250); }
pop.addEventListener('mouseenter', ()=>clearTimeout(hideT)); pop.addEventListener('mouseleave', hideSoon);
document.querySelectorAll('[data-ev]').forEach(el=>{
  const h = ()=>show(el, popHtml(el.dataset.ev));
  if(!touch){ el.addEventListener('mouseenter', h); el.addEventListener('mouseleave', hideSoon); }
  el.addEventListener('focus', h); el.addEventListener('blur', hideSoon);
  el.addEventListener('click', ev=>{
    if(touch){ ev.preventDefault(); if(cur===el && pop.style.display==='block') hideNow(); else h(); }
  });
});
document.querySelectorAll('[data-tip]').forEach(el=>{
  const h = (ev)=>{ if(ev.target.closest && ev.target.closest('[data-ev]')) return; show(el, esc(el.dataset.tip)); };
  el.addEventListener('mouseenter', h); el.addEventListener('focus', h);
  el.addEventListener('mouseleave', hideSoon); el.addEventListener('blur', hideSoon);
});
document.addEventListener('click', e=>{ if(!e.target.closest('[data-ev]') && !pop.contains(e.target)) hideNow(); });
document.addEventListener('keydown', e=>{ if(e.key==='Escape') hideNow(); });
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("intel_dir")
    ap.add_argument("--out")
    ap.add_argument("--recent-days", type=int, default=RECENT_DAYS)
    args = ap.parse_args()
    base = Path(args.intel_dir)
    ledger = base / "ledger.jsonl"
    if not ledger.exists():
        print(f"no ledger at {ledger}", file=sys.stderr)
        return 1
    entries, problems = load_ledger(ledger)
    rows, more = collect(entries, args.recent_days)
    problems += more
    ev = {e["id"]: e for e in entries if e.get("id")}
    report_md = (base / "report.md").read_text(encoding="utf-8") if (base / "report.md").exists() else ""
    title, glance, rest = split_sections(report_md)
    title = title or f"Software background check: {base.resolve().name}"

    sections = [
        ("glance", "At a glance", (f'<div class="glance">{md_to_html(glance, ev)}</div>' if glance else
                                    '<p class="muted">report.md has no "At a glance" section yet.</p>') + tiles(entries, rows)),
        ("entities", "Entities and owners", entity_graph(entries, ev)),
        ("stack", "Stack overview", stack_overview(rows, ev)),
        ("timeline", "Timeline", timeline(rows, entries, ev)),
        ("profile", "Evidence profile", evidence_profile(entries, ev)),
        ("report", "Full report", md_to_html(rest, ev) if rest else '<p class="muted">No report.md yet.</p>'),
        ("table", "Stack table", stack_table(rows, ev)),
        ("evidence", "Evidence", appendix(entries, ev)),
    ]
    nav = "".join(f'<a href="#{k}">{E(t)}</a>' for k, t, _ in sections)
    body = "".join(f'<section id="{k}"><h2>{E(t)}</h2>{c}</section>' for k, t, c in sections)
    data = json.dumps({k: {f: v.get(f) for f in ("kind", "statement", "sources", "based_on", "reasoning", "confidence", "status", "by")} for k, v in ev.items()},
                      ensure_ascii=False).replace("</", "<\\/")
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title><style>{CSS}</style></head>
<body><main>
<h1>{E(title)}</h1>
<div class="muted">Generated by render_report.py from ledger.jsonl and report.md on {date.today().isoformat()}. Every source chip opens the original page; hover or tap it for the quote, the dates and the kind of source.</div>
<nav>{nav}</nav>
{body}
</main><div id="pop" role="tooltip"></div>
<script type="application/json" id="evidence-data">{data}</script>
<script>{JS}</script>
</body></html>
"""
    out = Path(args.out) if args.out else base / "report.html"
    out.write_text(page, encoding="utf-8")
    for p in problems:
        print(f"WARNING {p}")
    print(f"report -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
