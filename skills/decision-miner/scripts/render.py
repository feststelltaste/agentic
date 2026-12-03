#!/usr/bin/env python3
"""decision-miner step 5: render the one report page, decision-report.html, plus decisions.csv. No LLM.

The page shows the essence: the architecture decisions sorted by impact, each with its ADR traceability at a
glance (five fields, found / partial / missing), expandable to the verified quotes and the open questions.
Above the list one line with the finding and the traffic-light table per ADR field; below it, folded, the
method, the history trust verdict, the human baseline (baseline.json, optional) and the limits.
One self-contained file, works offline. Everything comes from decisions.jsonl (validated).

Reads from --out: run.json, decisions.jsonl, validation.json, candidates_stats.json,
                  optional assessment.json, baseline.json, trust.md (verdict of git-repo-trust-audit)
Writes into --out: decision-report.html, decisions.csv
"""
import argparse
import csv
import datetime as dt
import html
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dm_common import load_config, read_jsonl  # noqa: E402

E = html.escape
VERDICT_LABEL = {"adr-ready": "ready", "needs-input": "needs input", "not-reconstructable": "not reconstructable",
                 "not-assessed": "not assessed"}
VERDICT_COLOR = {"adr-ready": "#2f7d4f", "needs-input": "#c2851d", "not-reconstructable": "#b23a3a",
                 "not-assessed": "#9a9a9a"}
STATUS_COLOR = {"found": "#2f7d4f", "partial": "#c2851d", "missing": "#b23a3a"}
LIMITS = [
    "Squash merges and rewritten history hide when and by whom. The verdict of git-repo-trust-audit is shown "
    "in the assessment; without it, dates and authors are unchecked.",
    "Decisions that leave no trace in the repository (organization, operations outside the repository, decisions "
    "to not do something) are not found.",
    "Signals are proxies. A jump in @Service count is a lead, not a finding.",
    "Title, category, change, relevance and reversibility are interpretation by the model.",
    "Rationale is only as good as the commit messages and files in the repository. Issue and pull request "
    "numbers are pointers; their content is not in the repository and was not used.",
    "First-parent walk: a merge counts as one change; the messages of merged commits are quotable, their "
    "individual diffs are not walked.",
]


def fail(msg):
    sys.exit("render: " + msg)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--config")
    ap.add_argument("--force", action="store_true", help="render even if validation failed (marked on the page)")
    args = ap.parse_args()
    cfg = load_config(args.config)
    out = args.out
    run = json.load(open(os.path.join(out, "run.json"), encoding="utf-8"))
    validation = json.load(open(os.path.join(out, "validation.json"), encoding="utf-8"))
    if validation["errors"] and not args.force:
        fail("validation.json has %d errors; fix the classification and run validate.py again"
             % len(validation["errors"]))
    stats = json.load(open(os.path.join(out, "candidates_stats.json"), encoding="utf-8"))
    decisions = read_jsonl(os.path.join(out, "decisions.jsonl"))
    by_id = {d["id"]: d for d in decisions}
    worktree = run["mode"] == "worktree"
    fields = cfg.get("readiness", {}).get("fields", ["context", "decision", "rationale", "alternatives",
                                                     "consequences"])

    assessment = load_optional(out, "assessment.json")
    baseline = load_optional(out, "baseline.json")
    check_model_files(assessment, baseline, by_id, fields, cfg)
    trust = None
    if os.path.exists(os.path.join(out, "trust.md")):
        trust = open(os.path.join(out, "trust.md"), encoding="utf-8").read().strip()

    write_csv(os.path.join(out, "decisions.csv"), decisions)
    page = build_page(run, stats, validation, decisions, by_id, fields, cfg, assessment, baseline, trust, worktree)
    path = os.path.join(out, "decision-report.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page)
    print("render: %d decisions -> %s" % (len(decisions), path))


def load_optional(out, name):
    p = os.path.join(out, name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def check_model_files(assessment, baseline, by_id, fields, cfg):
    errs = []
    if assessment:
        acfg = cfg.get("assessment", {})
        fs = assessment.get("findings") or []
        if not acfg.get("findings_min", 3) <= len(fs) <= acfg.get("findings_max", 5):
            errs.append("assessment.json: %d findings, expected %s to %s" % (len(fs), acfg.get("findings_min", 3),
                                                                             acfg.get("findings_max", 5)))
        for f in fs:
            if f.get("decision") not in by_id:
                errs.append("assessment.json: unknown decision %r" % f.get("decision"))
            elif f.get("field") not in fields:
                errs.append("assessment.json: unknown field %r" % f.get("field"))
            for key in ("text", "quote", "excerpt"):
                if key in f:
                    errs.append("assessment.json: findings may not carry %r; excerpts are copied from the "
                                "decision" % key)
    if baseline:
        for row in baseline.get("rows") or []:
            if row.get("status") not in ("dated", "present since the first commit", "not found"):
                errs.append("baseline.json: status %r for %r" % (row.get("status"), row.get("row")))
            for did in row.get("decisions") or []:
                if did not in by_id:
                    errs.append("baseline.json: unknown decision %r for %r" % (did, row.get("row")))
            if row.get("status") in ("dated", "present since the first commit") and not row.get("decisions"):
                errs.append("baseline.json: %r is %s without a decision as evidence" % (row.get("row"), row["status"]))
    if errs:
        fail("\n  ".join(["model files do not match the decisions:"] + errs))


def write_csv(path, decisions):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "date", "commit", "author", "category", "change", "title", "relevance", "verdict",
                    "rationale", "reversibility", "context", "decision", "rationale_status", "alternatives",
                    "consequences", "questions", "pointers", "links", "files"])
        for d in decisions:
            a = d["adr"]
            w.writerow([d["id"], d["date"][:10], d["short"], d["author"], d["category"], d["change"], d["title"],
                        d["relevance"], d["verdict"], d["rationale"], d["reversibility"],
                        a["context"]["status"], a["decision"]["status"], a["rationale"]["status"],
                        a["alternatives"]["status"], a["consequences"]["status"],
                        " | ".join(q["question"] for q in d["questions"]), " ".join(d["pointers"]),
                        " ".join("%s:%s" % (l["type"], l["to"]) for l in d["links"]),
                        " ".join(sorted({f for e in d["evidence"] for f in e["files"]}))])


# ------------------------------------------------------------------------------------------------- page


VERDICT_SHORT = {"adr-ready": "ADR-ready", "needs-input": "needs input", "not-reconstructable": "not reconstructable",
                 "not-assessed": "not assessed"}
LIGHT_COLOR = {"green": "#2f7d4f", "yellow": "#d9a21b", "red": "#b23a3a"}
FIELD_QUESTION = {"context": "Situation and problem stated?", "decision": "Clear what was decided?",
                  "rationale": "Stated why?", "alternatives": "Rejected options named?",
                  "consequences": "Accepted trade-offs named?"}
IMPACT_ORDER = {"high": 0, "medium": 1, "low": 2}
IMPACT_COLOR = {"high": "#b23a3a", "medium": "#d9a21b", "low": "#9a9a94"}


def impact_of(d, cfg):
    for rule in cfg.get("assessment", {}).get("impact") or []:
        if d["relevance"] in rule.get("relevance", []) and d["reversibility"] in rule.get("reversibility", []):
            return rule["level"]
    return "low"


def build_page(run, stats, validation, decisions, by_id, fields, cfg, assessment, baseline, trust, worktree):
    repo_name = os.path.basename(run["repo"].rstrip("/"))
    assessed = [d for d in decisions if d["verdict"] != "not-assessed"]
    other = [d for d in decisions if d["verdict"] == "not-assessed"]
    title = "Architecture decisions: %s%s" % (repo_name, " (worktree)" if worktree else "")
    body = [headline(run, assessed, fields, worktree, validation), adr_lights(assessed, fields, cfg),
            decision_list(assessed, other, by_id, fields, cfg),
            appendix(assessed, by_id, assessment),
            folded(run, stats, validation, trust, baseline, by_id)]
    return PAGE.format(title=E(title), body="\n".join(body), css=CSS,
                       generated=E(dt.datetime.now().isoformat(timespec="minutes")))


def headline(run, assessed, fields, worktree, validation):
    n = len(assessed)
    ready = sum(1 for d in assessed if d["verdict"] == "adr-ready")
    why = sum(1 for d in assessed if d["adr"]["rationale"]["status"] != "missing")
    scope = ("changes between %s and the working tree" % run["base"][:7]) if worktree else \
        ("%d commits of history" % run["commits"])
    warn = ('<p class="warn">Validation failed with %d errors; this page was forced and is not reliable.</p>'
            % len(validation["errors"])) if validation["errors"] else ""
    return ('%s<p class="lead"><b>%d architecture decisions</b> in %s. <b>%d</b> could be written up as an ADR '
            'from the repository alone; for <b>%d</b> the repository says at least partly why.</p>'
            % (warn, n, E(scope), ready, why))


def adr_lights(assessed, fields, cfg):
    """Short table: per ADR field, how much of it the repository holds, as a traffic light."""
    lights = cfg.get("assessment", {}).get("field_lights") or [
        {"light": "green", "label": "held", "min_score": 0.6},
        {"light": "yellow", "label": "partly held", "min_score": 0.25},
        {"light": "red", "label": "not held", "min_score": 0.0}]
    n = len(assessed)
    rule = "; ".join("%s from %d %%" % (l["light"], l["min_score"] * 100) for l in lights)
    h = ['<table class="lights"><tr><th>ADR part</th><th></th><th>Question</th><th>found · partial · missing</th>'
         '</tr>']
    for f in fields:
        c = Counter(d["adr"][f]["status"] for d in assessed)
        score = (c["found"] + 0.5 * c["partial"]) / n if n else 0.0
        light = next((l for l in lights if score >= l["min_score"]), lights[-1])
        bar = "".join('<i style="width:%.1f%%;background:%s"></i>' % (
            100.0 * c[st] / n if n else 0, STATUS_COLOR[st]) for st in ("found", "partial", "missing"))
        h.append('<tr><td><b>%s</b></td><td class="nw"><span class="dot" style="background:%s"></span>%s</td>'
                 '<td>%s</td><td><div class="bar">%s</div><span class="small">%d · %d · %d</span></td></tr>' % (
                     f.capitalize(), LIGHT_COLOR.get(light["light"], "#999"), E(light["label"]),
                     E(FIELD_QUESTION.get(f, "")), bar, c["found"], c["partial"], c["missing"]))
    h.append('</table><p class="rule">Light from (found + half of partial) / %d decisions; rule [own], '
             'signals.yaml: %s.</p>' % (n, E(rule)))
    return "\n".join(h)


def status_badge(status):
    return '<span class="st" style="color:%s">%s</span>' % (STATUS_COLOR[status], status)


def excerpt_html(fld):
    parts = []
    for q in fld["quotes"]:
        if q["source"] == "message":
            ref = "%s, commit message" % q["short"]
        elif q["source"] == "diff":
            ref = "%s, diff: %s" % (q["short"], q["path"])
        else:
            ref = "%s, %s lines %s" % (q["short"], q["path"], q["lines"])
        link = ('<a href="%s">%s</a>' % (E(q["url"]), E(ref))) if q.get("url") else E(ref)
        local = ('<details class="src"><summary>source</summary><pre>%s</pre></details>' % E(q["context"])) \
            if q.get("context") else ""
        parts.append('<div class="q"><q>%s</q><div class="ref">%s%s</div></div>' % (E(q["text"]), link, local))
    for s in fld.get("signals") or []:
        ref = "%s, diff: %s" % (s["short"], ", ".join(s["files"][:2]) + (" …" if len(s["files"]) > 2 else ""))
        link = ('<a href="%s">%s</a>' % (E(s["url"]), E(ref))) if s.get("url") else E(ref)
        parts.append('<div class="q"><div>%s</div><pre class="code">%s</pre><div class="ref">%s</div></div>'
                     % (E(s["detail"]), E("\n".join(s["lines"][:3])), link))
    return "".join(parts)


def decision_list(assessed, other, by_id, fields, cfg):
    rows = sorted(assessed, key=lambda d: (IMPACT_ORDER.get(impact_of(d, cfg), 3), d["date"]))
    head = "".join('<span class="fh" title="%s">%s</span>' % (E(FIELD_QUESTION[f]), f.capitalize())
                   for f in fields)
    rules = "; ".join("%s = relevance %s, %s to undo" % (r["level"], "/".join(r["relevance"]),
                                                        "/".join(r["reversibility"]))
                      for r in cfg.get("assessment", {}).get("impact") or [])
    h = ['<h2>Decisions by impact</h2>',
         '<div class="row hd"><span>Impact</span><span>Decision</span>%s<span>ADR</span></div>' % head]
    for d in rows:
        h.append(item(d, by_id, fields, impact_of(d, cfg)))
    h.append('<p class="rule">Impact is interpretation: the model\'s relevance and reversibility, combined by the '
             'rule [own] in signals.yaml: %s. Click a decision for quotes and open questions.</p>' % E(rules))
    if other:
        h.append('<details class="more"><summary>%d changes judged not architecture-relevant</summary><ul>%s</ul>'
                 '</details>' % (len(other), "".join('<li>%s <span class="small">%s %s</span></li>' % (
                     E(d["title"]), d["date"][:10], d["short"]) for d in other)))
    return "\n".join(h)


def item(d, by_id, fields, imp):
    dots = "".join('<span class="fd"><i style="background:%s" title="%s: %s"></i></span>' % (
        STATUS_COLOR[d["adr"][f]["status"]], f, d["adr"][f]["status"]) for f in fields)
    commit = ('<a href="%s">%s</a>' % (E(d["url"]), d["short"])) if d.get("url") else d["short"]
    summary = ('<summary class="row"><span class="nw"><span class="dot" style="background:%s"></span>%s</span>'
               '<span class="t">%s<span class="small"> · %s · %s · %s</span></span>%s'
               '<span><span class="badge" style="background:%s">%s</span></span></summary>' % (
                   IMPACT_COLOR.get(imp, "#999"), imp, E(d["title"]), d["date"][:10], commit, d["category"], dots,
                   VERDICT_COLOR[d["verdict"]], VERDICT_SHORT[d["verdict"]]))
    body = ['<div class="body">']
    body.append('<p class="small"><span class="interp">interpretation</span> %s, relevance %s: %s %s to undo: %s</p>'
                % (d["change"], d["relevance"], E(d["relevance_why"]), d["reversibility"].capitalize(),
                   E(d["reversibility_why"])))
    if d["links"]:
        body.append('<p class="small">%s</p>' % " · ".join('%s <a href="#%s">%s</a>' % (
            E(l["type"]), l["to"], E(by_id[l["to"]]["title"][:60])) for l in d["links"]))
    body.append('<table class="adr">')
    for f in fields:
        fld = d["adr"][f]
        ex = excerpt_html(fld) if fld["status"] != "missing" else '<span class="none">nothing in the repository</span>'
        body.append("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (f.capitalize(), status_badge(fld["status"]), ex))
    body.append("</table>")
    if d["questions"]:
        body.append('<div class="qs"><b>Open questions</b><ul>%s</ul></div>' % "".join(
            "<li>%s</li>" % E(q["question"]) for q in d["questions"]))
    if d["pointers"]:
        body.append('<p class="small">Pointers (content not in the repository): %s</p>' % E(" ".join(d["pointers"])))
    body.append("</div>")
    return '<details class="dec" id="%s">%s%s</details>' % (d["id"], summary, "".join(body))


def appendix(assessed, by_id, assessment):
    """Lists for a closer look, folded at the bottom: selected findings, reverted decisions, implicit ones."""
    h = ['<details class="more"><summary>Appendix: telling findings, reverted and implicit decisions</summary>'
         '<div class="body">']
    if assessment and assessment.get("findings"):
        h.append('<p><b>Telling findings</b> <span class="interp">selection by the model</span></p><ol>')
        for f in assessment["findings"]:
            d = by_id[f["decision"]]
            fld = d["adr"][f["field"]]
            h.append('<li><a href="#%s">%s</a>, %s: %s %s<div class="small">%s</div></li>' % (
                d["id"], E(d["title"]), f["field"], status_badge(fld["status"]),
                excerpt_html(fld) if fld["status"] != "missing" else '<span class="none">nothing in the repository'
                                                                     '</span>', E(f.get("why", ""))))
        h.append("</ol>")
    rev = [(d, [l["to"] for l in d["links"] if l["type"] == "removed later by"
                and by_id[l["to"]]["change"] == "reverted"]) for d in assessed]
    rev = [(d, later) for d, later in rev if later]
    if rev:
        h.append("<p><b>Introduced and later reverted</b></p><ul>")
        for d, later in rev:
            h.append('<li><a href="#%s">%s</a> %s &rarr; reverted %s</li>' % (
                d["id"], E(d["title"]), d["date"][:10], ", ".join(
                    '<a href="#%s">%s</a>' % (x, by_id[x]["date"][:10]) for x in later)))
        h.append("</ul>")
    implicit = [d for d in assessed if d["rationale"] == "implicit"]
    h.append("<p><b>Implicit decisions</b> (no stated reason in the repository): %d of %d</p><p class=\"small\">%s"
             "</p>" % (len(implicit), len(assessed), ", ".join('<a href="#%s">%s</a>' % (d["id"], E(d["title"]))
                                                               for d in implicit)))
    h.append("</div></details>")
    return "\n".join(h)


def folded(run, stats, validation, trust, baseline, by_id):
    h = ['<details class="more"><summary>Method, history trust and limits</summary><div class="body">']
    h.append('<p><b>History trust (git-repo-trust-audit):</b> %s</p>' % (
        E(trust) if trust else "not run; dates, authors and granularity are unchecked."))
    h.append('<p>Signals from %d commits (%d with signals) in %.1f s; %d candidates, %d below the noise weight, '
             '%d sent to the model, %d cut by the cap of %d; %d quotes verified verbatim against the repository. '
             'Facts come from scripts and the repository; impact, relevance, reversibility and titles are the '
             'model\'s interpretation.</p>' % (
                 run["commits"], run["commits_with_signals"], run["seconds"], stats["candidates_total"],
                 stats["noise_below_min_weight"], stats["sent"], stats["cut_by_cap"], stats["cap"],
                 validation["quotes_checked"]))
    if baseline:
        h.append('<p><b>Decisions people recognized in today\'s code</b></p><table class="data"><tr><th>Decision'
                 '</th><th>Status</th><th>Evidence</th><th>Note</th></tr>')
        for row in baseline.get("rows", []):
            ev = ", ".join('<a href="#%s">%s</a>' % (i, by_id[i]["date"][:10]) for i in row.get("decisions") or [])
            h.append("<tr><td>%s</td><td>%s</td><td>%s</td><td class=\"small\">%s</td></tr>" % (
                E(row.get("row", "")), E(row["status"]), ev or "-", E(row.get("note", ""))))
        h.append("</table>")
    h.append("<p><b>Limits</b></p><ul>%s</ul>" % "".join("<li>%s</li>" % E(i) for i in LIMITS))
    h.append("</div></details>")
    return "\n".join(h)


CSS = """
:root{--ink:#1d1d1b;--mute:#6b6b66;--line:#e2ded5;--bg:#fbfaf7}
*{box-sizing:border-box;min-width:0}body{margin:0;font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;color:var(--ink);background:var(--bg)}
main{max-width:1080px;margin:0 auto;padding:24px 20px 80px}h1{font-size:28px;margin:8px 0 4px}h2{font-size:20px;margin:32px 0 8px}
.lead{font-size:18px;margin:10px 0 18px}.small{font-size:13px;color:var(--mute)}.rule{font-size:12px;color:var(--mute)}
.warn{background:#fbe9e7;padding:8px 12px;border-left:4px solid #b23a3a}a{color:#1f5f99}
.nw{white-space:nowrap}.dot{display:inline-block;width:12px;height:12px;border-radius:6px;margin-right:6px;vertical-align:-1px}
table{border-collapse:collapse}.lights td,.lights th{padding:5px 12px;border-bottom:1px solid var(--line);text-align:left}
.bar{display:flex;width:200px;height:9px;border-radius:5px;overflow:hidden;background:#eee;margin-bottom:2px}.bar i{display:block;height:100%}
.row{display:grid;grid-template-columns:80px minmax(0,1fr) repeat(5,84px) 124px;gap:6px;align-items:center;padding:9px 10px}
.hd{font-size:11.5px;color:var(--mute);border-bottom:2px solid var(--ink)}.fh{text-align:center;cursor:help}
details.dec{border-bottom:1px solid var(--line);background:#fff}details.dec>summary{cursor:pointer;list-style:none}
details.dec>summary::-webkit-details-marker{display:none}details.dec[open]{background:#fffdf7}details.dec:target{outline:2px solid #c2851d}
.t{font-weight:600}.t .small{font-weight:400}.fd{text-align:center}.fd i{display:inline-block;width:14px;height:14px;border-radius:7px}
.badge{color:#fff;font-size:12px;padding:2px 8px;border-radius:10px;white-space:nowrap}
.body{padding:4px 14px 14px 108px}.adr{width:100%}.adr td{border-top:1px solid var(--line);padding:6px 8px;vertical-align:top;font-size:14px}
.adr td:first-child{width:110px;font-weight:600}.adr td:nth-child(2){width:70px}.st{font-weight:600}.none{color:var(--mute);font-style:italic}
.q{margin:2px 0 8px}q{quotes:"\\201C" "\\201D"}.ref{font-size:12px;color:var(--mute)}
details.src{display:inline-block;margin-left:8px}details.src pre{white-space:pre-wrap;font-size:12px;background:#f6f5f2;padding:6px;max-height:240px;overflow:auto}
pre.code{font-size:12px;background:#f6f5f2;padding:4px 6px;margin:2px 0;white-space:pre-wrap;word-break:break-all}
.interp{font-size:11px;text-transform:uppercase;color:#7a5b9a;border:1px solid #cdb9e0;border-radius:3px;padding:0 4px}
details.more{margin-top:28px;border-top:1px solid var(--line);padding-top:8px}details.more>summary{cursor:pointer;font-weight:600}
.data td,.data th{border-bottom:1px solid var(--line);padding:5px 8px;text-align:left;vertical-align:top;font-size:14px}
@media(max-width:760px){.row{grid-template-columns:70px minmax(0,1fr) repeat(5,22px)}.row>span:last-child,.hd>span:last-child{display:none}
.fh{font-size:0}.fh::first-letter{font-size:12px}.body{padding-left:14px}.bar{width:120px}}
@media print{details{display:block}details>*{display:block}}
"""

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>{css}</style></head>
<body><main>
<h1>{title}</h1>
<p class="small">decision-miner, {generated}. Every quote is verified verbatim against the repository.</p>
{body}
</main><script>{{const o=()=>{{const e=document.getElementById(location.hash.slice(1));if(e&&e.tagName==='DETAILS'){{e.open=true;e.scrollIntoView();}}}};addEventListener('hashchange',o);o();}}</script></body></html>
"""

if __name__ == "__main__":
    main()
