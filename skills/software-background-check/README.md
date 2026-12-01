# software-background-check

A skill for finding out who a company is and which software stack it builds and runs, starting from a company name, a product name or the URL of a system, from public sources and from code at hand: owners and changes of ownership from the company register, languages, frameworks, databases, cloud and business software from job postings, engineering blogs and talks, privacy policies and subprocessor lists, press, vendors' reference pages, public procurement, employer review portals (kununu, Glassdoor), passive DNS and web signals, and source code you lawfully hold. Typical sources per country (DE, AT, CH, UK, US, FR, NL, EU) are included as starting points.

The method follows the "Open-Source Intelligence" card of Pip Decks: guess first, read source after source, update the model, look for evidence to the contrary, stop at diminishing returns.

## Every statement with a reference

The result is a ledger (`ledger.jsonl`) of facts, inferences and hypotheses, a generated stack map and a report in which every line cites ledger IDs. Facts carry a verbatim quote from a saved snapshot or from `file:line`.

- `scripts/snapshot.py` saves a page (HTML, text, metadata with access time), respecting `robots.txt`.
- `scripts/stack_map.py` builds the stack map per system and layer and rates each entry by fixed rules (confirmed, likely, weak, historic) from signal, source class and date.
- `scripts/render_report.py` turns it into one self-contained HTML page: summary, a graph of product, manufacturer, operator and owners, the stack per layer with its strength, a timeline, the evidence profile, the full report and the evidence. Every citation is a source chip named after its site: a click opens the original source, hovering or tapping shows the quote, the dates and the kind of source.
- `scripts/check_ledger.py` fails when a quote is not in its source, a line does not exist, an inference has no facts behind it, a value is unknown, a report line has no reference, or a source family is missing from the coverage log.

## Use

Link or copy the folder into your agent's skills directory, e.g. `ln -s "$PWD/skills/software-background-check" ~/.claude/skills/software-background-check`, and ask, e.g. "what stack does <company> use, and who owns it".

    python3 scripts/snapshot.py <url> --out intel/<target>/snapshots
    python3 scripts/stack_map.py intel/<target>
    python3 scripts/check_ledger.py intel/<target>
    python3 scripts/render_report.py intel/<target>

Needs: Python 3 (standard library). Optional: `pdftotext` (poppler) for PDF sources, `dig` for DNS records, `syft` for an SBOM of code at hand.

## Boundaries

Public sources only, passive only (no scans), no pretexting, people only in their public role, source code only where you lawfully hold it. Details in `SKILL.md`.
