# Source families

What each family can show about the company and its stack, how to search it, and its pitfalls. Concrete sites per country: `sources-by-country.md`.

## A. Registers and official gazettes

- **Start with the imprint or legal footer** of the website: legal name, form, register and number, management.
- **Register extracts**: current and chronological. The chronological view shows changes of name, seat, purpose, management and capital with dates.
- **Shareholder documents**: shareholder lists (DE GmbH), confirmation statements and persons with significant control (UK), ownership in filings of listed companies (US). A new list or statement shows a change of ownership.
- **Accounts**: size class, revenue and staff where published, management report with risks and going concern notes. State the financial year; accounts appear months later.
- **Gazettes and insolvency notices**: mergers, liquidations, insolvencies.
- **Legal entity identifiers (LEI)**: GLEIF data links parents and children for entities that have an LEI.

**Pitfalls:** operating company, holding and brand may be three entities; follow the chain upwards with a source per link. The date of a shareholder list is not always the date of the deal; quote the date the document states.

## B. Code at hand

Only code you lawfully hold; read-only copy; run nothing outside a container.

- Manifests and lock files: `pom.xml`, `build.gradle*`, `package.json` and lock files, `requirements*.txt`, `pyproject.toml`, `go.mod`, `*.csproj`, `Gemfile.lock`, `composer.lock`. Lock files give exact versions.
- SBOM: `syft dir:<path> -o cyclonedx-json` if installed. Licences: `LICENSE`, `NOTICE`, headers, `scancode` if installed.
- Build and runtime: Dockerfiles, compose files, Helm charts, Terraform and other IaC, CI files (`.github/workflows`, `.gitlab-ci.yml`, `Jenkinsfile`, `azure-pipelines.yml`), config naming databases, queues and cloud services.
- Third-party services: client SDKs (payment, CRM, cloud, monitoring) show what the software talks to.
- Age and activity: first and last commit, commits per year, framework versions against their release dates ("old version" is a fact, "unmaintained" an inference).
- Team: number of authors and mail domains over time (counts and domains, no names). Domains of service providers show outsourcing.

## C. Own technical publications

- Engineering blog, tech radar, architecture write-ups, postmortems.
- Talks by employees: conference programmes, speaker pages, recorded talks, slide sharing sites. Search the company name on the programme pages of the relevant conferences (see the country file) and on video platforms.
- Public code: organisation on GitHub or GitLab, published packages (npm, Maven Central, PyPI, NuGet, Docker Hub), SDKs and API docs, OpenAPI files, changelogs.
- Status page (the provider is often visible in the domain or the page footer), developer portal.

**Pitfalls:** a talk reflects one team at one time; date it. Open source projects of employees are not necessarily the company's stack.

## P. Product documentation and distribution

For a product, its own documentation is often the most exact source of its stack, because operators need to know what to install.

- **System requirements**: supported databases and versions, application servers, runtimes (Java, .NET, Node), operating systems, browsers, virtualisation and cloud platforms.
- **Installation and operations guides**: architecture overview, components, ports and protocols as documented for operators, backup procedures (which reveal the database), configuration file examples.
- **Open source licence notices**: "third-party notices", "open source attributions", `NOTICE` or `THIRD-PARTY` files on download pages or in the help menu list bundled libraries, often with versions.
- **Release notes and changelogs**: upgrades of frameworks and runtimes, dropped platforms, migrations, with dates.
- **Download pages and package metadata**: installer formats, container images on public registries (base image and labels as published), package dependencies declared in public registries.
- **Integration docs and API references**: protocols, formats, authentication providers.
- **Product review sites** (G2, Capterra, OMR Reviews, TrustRadius) list the vendor, deployment options and integrations; user reviews sometimes describe the technology. Class `review-portal`.
- **Trademark registers** answer who owns the product name (see the country file); class `register`.

Record each finding with the product as `system`. Documentation of an old version describes that version: keep the version and date.

**Pitfalls:** "supports PostgreSQL and Oracle" means the product runs on either; record `runs` with both and say that the customer chooses. Documentation hosted by a reseller or partner is `third-party-reference`.

## D. Job postings and freelance projects

- Career page of the company (its applicant tracking system often shows in the URL: Personio, Workday, Greenhouse, Lever, SmartRecruiters, and is itself a `business-apps` fact).
- Job boards of the country, IT-specific boards, LinkedIn Jobs, archived postings in the web archive.
- Freelance project platforms: projects for an end client sometimes name it or describe its stack in detail.
- Read for: languages, frameworks, databases, cloud, CI/CD, monitoring, methods, team names, product names, locations, remote, seniority, number of open positions over time, words like "migration", "modernisation", "legacy", "replace".
- Record "required" and "nice to have" separately (`job-required`, `job-optional`; signals `hiring-for`, `nice-to-have`).

**Pitfalls:** recruiters and agencies post for clients without naming them; use only postings that name the target. Postings disappear; snapshot at once and keep the published date. Many postings for the same role over a long time can mean growth or turnover: an inference with both readings.

## E. Official website, legal pages, press

- About, products, customers, locations, team, careers, blog, press section; earlier versions in the web archive.
- **Privacy policy**: names processors for hosting, analytics, CRM, newsletter, support, video calls, often the most concrete technical source on a website.
- **Subprocessor list, trust center, security page, DPA**: SaaS companies publish lists of subprocessors with purpose and location (cloud provider, database service, email, monitoring, support tools).
- Press releases: deals, launches, partnerships, management changes, new owners, migrations.
- Annual reports and investor relations for larger companies.

**Pitfalls:** marketing language ("cloud native", "AI powered") is the company's claim; quote it as such. The website stack belongs to the system `website`.

## F. Others about the company

- Vendor reference pages, case studies, customer logos: search `"<company>" site:<vendor-domain>`, `"<company>" case study`, `"<company>" Referenz`, `"<company>" success story`.
- Partner directories of cloud, ERP, CRM and other platform vendors.
- Integration marketplaces (apps the company offers on other platforms).
- Trade press and local press about the company.
- Customers of the company naming it as supplier.

**Pitfalls:** reference pages stay online after contracts end; date them. A case study names a project, not the whole company. Check that a logo or text identifies the target, not a namesake.

## G. Public procurement

- Award notices name supplier, buyer, subject and value. Search the company as **supplier** (what it sells to the public sector, with which product) and as **buyer** if it is publicly owned (which products and services it buys).
- Tender documents sometimes describe the existing system landscape in detail.

**Pitfalls:** framework contracts name many suppliers; an award is not a delivery.

## H. Employer review portals

- kununu (strong in DE, AT, CH), Glassdoor (international), Indeed company reviews, and the review sections of country-specific job boards.
- Read for: technology and tooling ("outdated", "legacy", "Java 8", "SAP", "everything in Azure"), development process, outsourcing, team size and turnover, the time around an acquisition or a change of management, salaries as a sign of seniority.
- Company profiles on the portals list employee counts, locations and sometimes benefits; these are the company's own data.
- Record each relevant review as a fact with its date. A single review is weak; a pattern across reviews and years is a finding. The stack map counts `review-portal` as its own class, so it can turn a job posting signal into "likely".

**Pitfalls:** reviews are opinions of individuals and may be outdated, exaggerated or written by the company itself. Never quote names or identifying details. The portals usually forbid scraping: ask the user to save the pages.

## I. Website as a visitor sees it

Only what an ordinary visitor of the public website sees, and only for the systems `website` and `business-apps`.

- The cookie banner and consent settings list analytics, marketing and support tools by name.
- The page source of public pages shows the CMS and embedded third-party services (as any browser does).
- The MX record of the main domain (`dig MX <domain>`) names the mail provider. Write the command and output into a snapshot file.
- App store listings: developer, version history, release notes.

**Not part of this skill:** subdomain lists, certificate logs, trying paths, parameters or credentials, calling APIs or fetching configuration files, analysing JavaScript bundles for internals, port or vulnerability scans, fingerprinting tools run against the company's systems. These belong to security assessments, which need the company's authorisation.

**Pitfalls:** the website is often built by an agency on a different stack than the product. Never transfer a website finding to the product.

## J. Aggregators

Company data (North Data, Moneyhouse, Pappers, OpenCorporates, Crunchbase, Dealroom), technology profiles (BuiltWith, Wappalyzer, StackShare, HG Insights, Enlyft), job ad statistics (ITJobsWatch for the UK). Use them to find the primary source and to see trends. Cite the primary source.

## K. Forums and anonymous boards

Reddit, Blind, Hacker News comments, regional developer forums. Leads only; never alone; no names.
