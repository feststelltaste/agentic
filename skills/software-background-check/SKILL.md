---
name: software-background-check
description: Background check and briefing on a company, a software product or a system URL. Finds who makes, runs and owns it and which tech stack it uses, with a verified source for every statement, and renders an HTML report with summary, ownership graph, stack map and timeline. It reads company and trademark registers, product docs, job postings, engineering blogs, talks, privacy policies, press, vendor references, procurement, kununu and Glassdoor, code at hand; typical sources per country (DE, AT, CH, UK, US, FR, NL, EU). Use it whenever someone asks for a briefing, profile, overview or background on a company, vendor, supplier, client or product, its tech stack or technologies, who is behind it or who owns it, also in German ("Briefing über", "Tech-Stack von", "wer steckt hinter", "Hintergrund zu", "was setzt die Firma ein"), even if they do not say research. Not for security reconnaissance.
---

# Software Background Check

Two questions about a company, a product or a system behind a URL: **who makes and owns it, and which software stack does it run on?** And for every answer: **what is it based on?** The check is about software and the companies behind it, never about individual people.

Much of this is public, but spread out: the register holds owners and accounts, job postings name languages and tools, engineering blogs and talks describe architectures, vendors list the company as a customer, the privacy policy names hosting and SaaS providers, employees describe the tooling on review portals. Code at hand settles many questions outright. An agent can read far more of this than a person. It also fills gaps from memory, confuses companies with similar names and turns a buzzword in a job posting into "they run X in production". This skill keeps the reading and drops the guessing: **no statement without a reference, and every stack entry shows how strong its evidence is.**

The method follows the "Open-Source Intelligence" card of Pip Decks (strategy cards, category Adapt): guess first, read sources one after another, update the model, look for evidence to the contrary, stop at diminishing returns.

## Run it through, do not propose it

The user wants the finished background check, not a plan for one. Work through every source family in one run and do the work yourself: search, fetch, save, record. Do not stop to ask for a guess, a folder or permission to continue, and do not end with suggestions such as "next: check the commercial register and job postings" when you could have done that yourself. The only things left to the user are those you cannot do: paid or restricted registers, logins, documents only they hold. Name those precisely in the limits section.

A thin report is the usual failure, and it has two causes: families skipped, and findings dropped because a page could not be saved. Both are handled below: the coverage log makes skipped families visible, and the fallback chain for saving sources means a finding is never dropped only because a fetch failed.

## Rules of evidence (read first)

- **Every statement has a reference.** Either a URL with access date, a saved snapshot and a verbatim quote, or a local file with line number and verbatim quote. A statement without one does not go into the result, also not as background knowledge and not if the model is "sure".
- **Three kinds of statements, kept apart:**
  - `fact`: what a source says, quoted. "The posting requires PostgreSQL."
  - `inference`: what follows from facts, with the fact IDs and the reasoning in one sentence. "The order platform probably runs on PostgreSQL." An inference never cites a web page directly.
  - `hypothesis`: an own guess from step 2, open until facts confirm or refute it. Shown only in its own section.
- **Quote, do not paraphrase.** The quote must occur in the snapshot or file. The script checks it.
- **Pin the identity.** Name, legal form, register court and number, seat (or the national equivalent). Check that every source is about this entity and not a namesake, a sister company or the group.
- **Pin the system.** A company runs several systems: the product it sells, internal IT, the marketing website, systems of acquired companies. Every stack entry names its system. The website built by an agency on WordPress says nothing about the product backend.
- **Signal is not usage.** A posting that lists Kafka under "nice to have" is weak evidence that Kafka runs in production. Every stack fact carries a `signal` (what the source says about the technology) and every source a `source_class` (what kind of source it is). The stack map derives the strength from both.
- **Date everything.** Keep the source's date (published, financial year, commit date, review date) apart from the access date. A stack seen only in 2019 is history.
- **Aggregators are leads, not sources.** North Data, Moneyhouse, Pappers, OpenCorporates, Crunchbase, BuiltWith, Wappalyzer, StackShare: use them to find the primary source and cite that. If the primary source cannot be reached, record the aggregator fact anyway with `aggregator: true` rather than leaving it out; it stays weak and the report says so.
- **The model's memory is not a source.** Turn what you "know" into a hypothesis and look for a source.
- **Contradictions are results.** Both sources go into the ledger, the report names the contradiction.
- **Absence is not evidence.** "No posting mentions Kubernetes" does not mean they do not use it. The stack map has no "not used" column.

## Boundaries (legal and ethical)

This is desk research, the way an analyst or a journalist works: read what the company and others publish for readers. It is not reconnaissance of the company's systems. The test for every step: would the company expect people to read this? A job posting, a privacy policy or a register entry, yes. Anything that probes how its systems are built from the outside, no.

- Public sources only. No logins you do not own, no paywalls bypassed, no pretexting, no social engineering.
- Read published pages as an ordinary visitor. No port or vulnerability scans, no enumeration of subdomains or paths, no trying parameters or credentials, no calls to APIs, no fetching of configuration files, no tools that fingerprint the company's infrastructure. Nothing that puts load on its systems.
- Out of scope, and declined if asked: attack surface, exposed services, vulnerabilities, leaked credentials or breach data, harvesting employee names or e-mail addresses, finding ways into the company. Point the user to an authorised penetration test or security assessment instead.
- Personal data only as far as the question needs it (GDPR and similar). People appear in their public role from the register (managing director, shareholder). Employees from job sites, review portals, talks or social media appear as roles ("a platform engineer"), not by name. No profiles of individuals.
- Source code only where you lawfully hold it (delivered for a review, open source, escrow) and within those terms. Run nothing outside a container.
- Restricted or paid registers (for example the German Transparenzregister, the Austrian Firmenbuch) only with the user's own access. Say when a question can only be answered there.
- `snapshot.py` respects `robots.txt`. When it declines or fails, fetch that single page with your own web tool on the user's behalf, as a person reading it would; no bulk crawling of a site.

## Folder

Do not ask where to put it; decide by this rule and name the path in your first message:

- the user named a folder: use it
- the current working directory is not inside a Git repository: `intel/<target>/` there
- it is inside a Git repository: `intel/<target>/` next to the repository root (`<repo-root>/../intel/<target>/`), never inside the repository. Snapshots of third-party pages, register documents and notes about a company do not belong in a repository with skills or code, and some of them must not be published.
- never inside the skill

The folder holds:

    intel/<target>/
      scope.md          target, identity, systems, questions, out of scope
      hypotheses.md     the own guess from step 2
      ledger.jsonl      one statement per line (format in references/ledger.md)
      snapshots/        saved sources
      code/             (optional) read-only copy or link of code at hand
      coverage.md       one line per source family: done, blocked (why) or not applicable
      stack-map.md      generated by scripts/stack_map.py, never edited by hand
      report.md         the result, every content line with ledger IDs
      report.html       generated by scripts/render_report.py: the page the user reads

## How to run it

### 1. Target, systems, questions

There are three ways in. Research uses what is available on the web; ask the user for documents they hold (contracts, manuals, code) where the web has nothing.

**From a company name:** go straight to `scope.md`.

**From a product name:** first find who makes it, because every later source hangs on the legal entity.

- product website: imprint or legal footer, "about" page, licence terms or EULA (they name the licensor), copyright line in the product or its documentation
- trademark registers: the owner of the product name as a word mark (see the country file), with filing date
- app stores and software catalogues: the developer or vendor field; product review sites (G2, Capterra, OMR Reviews, TrustRadius) name the vendor
- package registries and repositories if the product is distributed there: publisher and the maintainers' organisation
- press and the web archive: was the product acquired, renamed, spun off, or sold under licence (white label, OEM)? Then maker and seller differ; record both and their relation with sources.

**From the URL of a system:** open that one page as an ordinary visitor and read what it shows. Nothing beyond the page and the links it offers.

- who operates it: imprint, legal footer, privacy policy linked from the page, the organisation name in the certificate details the browser shows (only in organisation-validated certificates)
- which product it is: product name, logo, "powered by" line, version shown on the page, links to the help or documentation of a vendor, the title and branding of a login page if the URL leads there
- which website tools it uses: cookie banner, page source as the browser shows it
- then continue from the product name (manufacturer) and from the operator (company). Operator and manufacturer are often different companies: an insurer runs a portal built on a vendor's product. Keep them as two entities.

Record the chain (product or URL → manufacturer, URL → operator) as facts in the ledger before anything else. If the trail leads to several candidates, stop and ask the user. Then treat the product as the main system in `scope.md`.

Write `scope.md`:

- **identity**: legal name, legal form, register and number, seat. The imprint (legally required in Germany, Austria and Switzerland) or the footer of the website names these. Note parent, subsidiaries and brands if visible.
- **country**: where the entity and its main locations are registered. This decides which registers, job boards and review portals to use (see `references/sources-by-country.md`).
- **systems of interest**: the product (name it), internal IT, the website, acquired products. Usually the product matters most.
- **questions**, ranked. Typical: Which languages and frameworks does the product use? Which databases and cloud? Which business software (ERP, CRM)? Is the stack changing? How big is the engineering team, where is it? Who owns the company, did that change recently, how stable is it?
- **out of scope**, if the user named anything.

### 2. Guess first

Before any research, write `hypotheses.md` (IDs `H1`, `H2`, ...). If the user gave a guess in the request, write it down in their words; otherwise write your own from the name and the first page you saw, and continue without waiting. Lists:

1. Who benefits from the company's work, what value do they get, what work does the company do for it (the three lists of the Pip Decks card)?
2. The expected stack per layer and per system.
3. Expected size, age, ownership.

The research then looks for evidence **against** these too, and the report shows where the picture changed.

### 3. Read sources

If your agent can run sub-agents, give the families to them in parallel (for example A and E, P, D, C and F and G, H and I), each with this skill, the target's identity from step 1 and the snapshot folder. They return their facts with sources; you assign the IDs, append to the ledger and keep `coverage.md`. This is how breadth comes cheaply; without sub-agents, do the families one after another.

Work through **all** source families. Start with identity (A, E), then the product (P), job postings (D), own technical publications (C), others (F, G), review portals (H), the website (I), and code (B) if any is at hand. Use aggregators (J) and forums (K) to find leads for the others. What each family shows and its pitfalls are in `references/sources.md`; concrete registers, job boards, review portals, procurement portals and trade press per country in `references/sources-by-country.md`. These lists are suggestions: check that a source is still available and what it costs before relying on it.

| Family | Gives mainly | `source_class` |
|---|---|---|
| A. Registers and official gazettes | identity, owners, changes of ownership, management, size, accounts, insolvency | `register` |
| B. Code at hand | exact stack and versions, hosting, CI, age, team size | `code` |
| C. Own technical publications | architecture, stack in production, migrations | `own-technical` (engineering blog, talks, public repos and packages, API docs, status page) |
| P. Product documentation and distribution | the product's stack, often exact: runtimes, databases, operating systems, browsers, bundled libraries with versions | `product-docs` (system requirements, installation and operations guides, open source licence notices, release notes, changelogs, download pages) |
| D. Job postings and freelance projects | stack, tools, team structure, growth, locations | `job-required`, `job-optional` |
| E. Official website, legal pages, press | products, hosting and SaaS providers (privacy policy, subprocessor list, trust center), deals, owners | `own-official` |
| F. Others about the company | products the company uses, partnerships, customers | `third-party-reference` (vendor case studies and reference pages, partner directories, trade press) |
| G. Public procurement | contracts won or awarded, products bought, suppliers, values | `procurement` |
| H. Employer review portals | team size, tooling and legacy as employees see it, morale, turnover, changes after an acquisition | `review-portal` (kununu, Glassdoor, Indeed company reviews) |
| I. Website as a visitor sees it | website CMS, analytics, consent and marketing tools, mail provider | `footprint` (cookie banner, page source of public pages, the MX record of the main domain) |
| J. Aggregators | leads to primary sources | `aggregator` |
| K. Forums and anonymous boards | leads only | `rumour` (Reddit, Blind, Hacker News comments) |

Two families deserve a full sweep rather than a sample:

- **Job postings**: collect all current postings of the company and as many archived ones as the web archive holds, snapshot each, and record one fact per technology per posting. The stack map then shows how often and since when a technology appears, which separates the core stack from one team's wish list.
- **Employer reviews**: read all reviews of the last two or three years on each portal, filter for technology, tooling, legacy, migrations, outsourcing and ownership changes. Employees often name what job postings leave out ("still on Java 8", "everything moved to Azure after the takeover"). One review is an anecdote: record it as a fact with its date, and let the stack map weigh it.

Log each family in `coverage.md` as you finish it, one line each: `A done: imprint, Unternehmensregister, North Data (lead); 6 facts` or `G blocked: no procurement notices found under the name or the register number` or `B not applicable: no code at hand`. The checker fails if a family is missing.

For each finding:

1. Save the source, trying in this order until one works:
   1. `python3 scripts/snapshot.py <url> --out intel/<target>/snapshots` (HTML, text and metadata; PDFs with text if `pdftotext` is installed)
   2. your own web fetch tool, then store what it returned: `python3 scripts/snapshot.py <url> --out intel/<target>/snapshots --text-from <file> --by agent-tool` (or pipe it in with `--text-from -`)
   3. the web archive copy (`https://web.archive.org/web/<url>`), stored the same way with `--by archive`
   4. the search result snippet that showed the finding, stored with `--by search-result`; the fact gets `confidence: low`
   Pages that need JavaScript (many register portals, job boards) usually fail in step 1 and work in step 2 or 3. A finding is dropped only if none of the four works, and then it goes into the coverage log as blocked.
   For a DNS lookup of the mail record, write the command and its output into a text file in `snapshots/`.
2. Add one fact per line to `ledger.jsonl` with the verbatim quote; for stack facts add the `stack` block. Format: `references/ledger.md`.
3. Check identity and system: which entity, which system?

For code at hand: list manifests and lock files, run `syft dir:<path>` if installed, read Dockerfiles, compose and Helm files, IaC, CI files, config files naming databases, queues and cloud services, client SDKs of third-party services. Cite `file:line`. From Git: first and last commit, commits per year, number of authors and their mail domains (counts and domains only, no names).

### 4. Update the model, look for counter-evidence

After each family run `python3 scripts/stack_map.py intel/<target>` and compare the map with `hypotheses.md`. Mark each hypothesis `supported` or `refuted` with the IDs, or leave it `open`. Then ask: **what would show this is wrong?** and look for that. Typical counter-checks: is the technology still in current postings or only in old ones? Does the engineering blog or a review describe a migration away from it? Is the vendor reference older than the change of ownership? Does it belong to the product or to the website?

### 5. Stop at diminishing returns, per family

Diminishing returns ends the reading within a family (the next ten results repeat what you have), never the run as a whole. Stop when every family in `coverage.md` is `done`, `blocked` with a reason, or `not applicable`.

### 6. Check and report

    python3 scripts/stack_map.py intel/<target>      # writes stack-map.md
    python3 scripts/check_ledger.py intel/<target>   # fails on any unbacked statement or missing family
    python3 scripts/render_report.py intel/<target>  # writes report.html

Fix every error. Warnings (aggregator only, old source, unused entries) go into the report as limits. Write `report.md`, starting with a title line (`# Software background check: <target>`) and then:

0. **At a glance** (a section with exactly this heading): five to seven bullets a busy reader can stop after, each with IDs: who makes and operates it, who owns it and since when, the core stack with its strength, what is changing, the biggest uncertainty
1. **entities**: how the target was traced (product or URL to manufacturer and operator), then per company identity with register data, owners and changes of ownership with dates, management, size and accounts as published, each with IDs
2. **stack summary** per system: a few sentences, each with IDs, stating strength in words ("confirmed by the code", "required in 14 postings since 2023", "one optional mention only")
3. **stack map**: copy the tables from `stack-map.md`; they carry IDs
4. **change over time**: technologies that appear, disappear or are named in migrations
5. **third-party products and providers**: business software, cloud, SaaS, with source
6. **hypotheses**: supported, refuted or open, and how the picture changed
7. **contradictions** between sources
8. **limits**: families not read, unreachable sources, restricted registers, newest source per question, warnings of the checker
9. **open questions** for the company or for the code review, and the few things only the user can do (paid register extract, a login, a document); never research you could have done yourself

Every content line in the report carries at least one ledger ID in square brackets, except in the sections for limits, open questions and scope.

Then render `report.html` and give the user its path. That page is the result they read: the summary, a graph of product, manufacturer, operator and owners, the stack per layer with its strength, a timeline, the evidence profile, the full report and the evidence. Every citation in it is a source chip named after the site it leads to (never a bare ID): a click opens the original source, and hovering or tapping shows a preview with the statement, the quote, the dates and the kind of source. Neighbouring citations to the same page merge into one chip. In `report.md` write citations only as bracketed IDs (`[C12]`, `[C12, I3]`) and never mention an ID as plain text, since only bracketed IDs become chips. The page is self-contained and its source links are absolute, so it also works when it is published online; local snapshot links show only when it is opened from disk. Facts about makers, operators and owners carry a `relation` block (see `references/ledger.md`) so the graph and the timeline can show them.

## Stack map rating

`scripts/stack_map.py` groups the stack facts by system, layer and technology and rates each entry by fixed rules, so the rating is reproducible and not the model's opinion:

- **confirmed**: a `runs` or `builds-with` fact from `code`, `own-technical` or `product-docs`, or `customer-of` from `own-official`, `third-party-reference` or `procurement`, with a recent source
- **likely**: `hiring-for` in at least two facts, or signals from at least two different source classes (aggregators and forums do not count), with a recent source
- **weak**: everything else, for example one `nice-to-have`, a single review, only `mentions`, only aggregators or footprint
- **historic**: the newest source is older than two years, or the newest signal is `migrating-from`

The thresholds are own decisions; they are constants at the top of the script. Say in the report if they were changed.

## What this skill does not do

- It does not judge the company or its stack. It shows what can be shown and how strongly.
- It does not establish completeness. A stack map lists what was found, not everything that exists.
- It does not verify that a source tells the truth. A press release is the company's own claim, a review one employee's view; the report says whose claim it is.
- It does not access anything non-public, and it does not scan systems.
