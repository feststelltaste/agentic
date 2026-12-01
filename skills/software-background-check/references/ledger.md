# Ledger format

`ledger.jsonl` holds one JSON object per line. `scripts/check_ledger.py` validates it, `scripts/stack_map.py` reads the stack facts from it.

## Examples

```json
{"id": "C4", "kind": "fact", "statement": "A backend posting requires Java 17 and Spring Boot.", "sources": [{"type": "url", "ref": "https://example.com/jobs/123", "snapshot": "snapshots/3f2a9c.txt", "quote": "Java 17, Spring Boot 3", "accessed": "2026-12-01", "published": "2026-03-14", "source_class": "job-required"}], "stack": {"system": "product", "layer": "backend", "technology": "Spring Boot", "signal": "hiring-for"}, "confidence": "high"}
{"id": "C9", "kind": "fact", "statement": "The delivered code uses Spring Boot 3.2.5.", "sources": [{"type": "file", "ref": "code/pom.xml", "line": 18, "quote": "<version>3.2.5</version>", "source_class": "code", "published": "2026-10-02"}], "stack": {"system": "product", "layer": "backend", "technology": "Spring Boot", "version": "3.2.5", "signal": "runs"}, "confidence": "high"}
{"id": "C12", "kind": "fact", "statement": "The shareholder list of 2025-06-30 names Example Holding GmbH as sole shareholder.", "sources": [{"type": "register", "ref": "HRB 12345, Amtsgericht Musterstadt", "snapshot": "snapshots/gl-2025.txt", "quote": "Example Holding GmbH", "accessed": "2026-12-01", "published": "2025-06-30", "source_class": "register"}], "confidence": "high"}
{"id": "C15", "kind": "fact", "statement": "A review from 2026 says the core system still runs on Java 8.", "sources": [{"type": "url", "ref": "https://www.kununu.com/de/example/kommentare", "snapshot": "snapshots/kununu-1.txt", "quote": "Kernsystem läuft immer noch auf Java 8", "accessed": "2026-12-01", "published": "2026-05-02", "source_class": "review-portal"}], "stack": {"system": "product", "layer": "backend", "technology": "Java", "version": "8", "signal": "runs"}, "confidence": "low"}
{"id": "I2", "kind": "inference", "statement": "The product backend is built with Spring Boot.", "based_on": ["C4", "C9"], "reasoning": "The delivered code and a current posting agree.", "confidence": "high"}
{"id": "H3", "kind": "hypothesis", "statement": "The product runs on AWS.", "status": "open"}
```

## Fields

- `id`: `C…` facts, `I…` inferences, `H…` hypotheses. Unique.
- `kind`: `fact`, `inference` or `hypothesis`, matching the ID prefix.
- `statement`: one statement in the report's language. A quote in another language stays verbatim in `quote`.
- `confidence`: `high`, `medium`, `low`.

### Sources (facts only)

- `type`:
  - `url`: needs `ref` (the URL), `snapshot`, `quote`, `accessed`
  - `register`: like `url`; `ref` holds register and number, `snapshot` the saved document
  - `file`: needs `ref` (path relative to the intel folder or absolute), `line`, `quote`
  - `user`: information the user gave, with `quote` and `accessed`
- `source_class`: `register`, `code`, `own-technical`, `job-required`, `job-optional`, `own-official`, `third-party-reference`, `procurement`, `product-docs`, `review-portal`, `footprint`, `aggregator`, `rumour`. Required on every source of a stack fact.
- `published`: ISO date of the source (posting, article, document, commit, review). Strongly recommended; the stack map uses it for first and last seen and for recency.
- `aggregator: true`: marks a secondary source regardless of class.

### Stack block (facts only)

- `system`: free text, keep the names from `scope.md` (a product name, "internal IT", "website")
- `layer`: `frontend`, `backend`, `data`, `integration`, `infrastructure`, `delivery`, `observability`, `security-identity`, `ai-ml`, `business-apps`, `website`, `other`
- `technology`: canonical name, consistent spelling ("PostgreSQL" everywhere, not "Postgres" in one place). The stack map warns on variants.
- `version`: optional
- `signal`:
  - `runs`: in use, per code, product documentation (system requirements, licence notices), an own technical description of production, or an employee review
  - `builds-with`: development or delivery tooling in use
  - `hiring-for`: required in a job posting
  - `nice-to-have`: optional in a job posting
  - `migrating-to`, `migrating-from`: a stated migration
  - `customer-of`: named as customer by a vendor, in a procurement award, or the company names the provider (privacy policy, subprocessor list, press)
  - `mentions`: named without saying how it is used

### Inferences

- `based_on`: fact or inference IDs, never hypotheses
- `reasoning`: one sentence
- no `sources`

### Hypotheses

- `status`: `open`, `supported` or `refuted`
- `by`: fact or inference IDs, required unless `open`

### Relation block (facts and inferences, optional)

For facts about who makes, operates, sells or owns what. `render_report.py` draws them as a graph and puts dated ones on the timeline.

```json
{"id": "C11", "kind": "fact", "statement": "Example Holding GmbH holds all shares of Example Software GmbH.", "sources": [ ... ], "relation": {"subject": "Example Holding GmbH", "predicate": "owns", "object": "Example Software GmbH", "date": "2025-06-30", "share": "100%"}, "confidence": "high"}
```

- `subject`, `object`: names as they should appear in the graph; use the same spelling everywhere
- `predicate`: `makes` (manufacturer → product), `operates` (operator → system or URL), `sells` (reseller → product), `owns` (shareholder → company), `parent-of` (group → company), `acquired` (buyer → company or product), `renamed-to` (old name → new name), `uses` (company → third-party product)
- `date`: ISO date of the event or the document, optional
- `share`: optional, for `owns`

## coverage.md

One line per source family, starting with its letter and a status, so `check_ledger.py` can read it:

```
A done: imprint, Unternehmensregister (accounts 2024), North Data as lead; 6 facts
P done: system requirements 2026, third-party notices; 9 facts
G blocked: no notices found under the name or register number on TED and service.bund.de
B not applicable: no code at hand
```

Families A, B, C, D, E, F, G, H, I and P must appear; J and K may.
