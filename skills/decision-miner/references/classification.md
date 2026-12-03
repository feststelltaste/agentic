# Classifying candidates (step 3)

The scripts found the candidates; you name, group and classify them, and you collect what the repository says about each decision. You never write evidence, and you never write a statement that is not a verbatim quote.

Read `example-spring-petclinic.md` once for what counts as a decision. Input: `batches/batch-NN.md` (one block per candidate: commit message, messages of merged commits, signals with ids, links to other candidates, a bounded diff excerpt).
Output: `classified/batch-NN.jsonl`, **one JSON object per candidate, one per line**, every candidate of the batch exactly once.

## What counts as a decision

Heuristic, after Michael Nygard ("Documenting Architecture Decisions", 2011): a decision is architecture-relevant when it affects at least one of

- **structure**: layers, modules, packages, components;
- **quality** (non-functional characteristics): it is the architectural answer to a quality requirement. Ask which one, in ISO/IEC 25010 terms: performance efficiency, compatibility, usability, reliability, security, maintainability, portability (OAuth answers security, caching answers performance efficiency, versioned schema migrations answer maintainability);
- **dependencies**: frameworks, databases, external systems the code is built on;
- **interfaces**: APIs, protocols and integrations at the system boundary;
- **construction techniques**: how the system is built, tested, packaged and delivered.

Use it to judge relevance, not as a field to fill. A library added for one feature (a JSON or PDF helper) affects none of these in a way that matters: no decision, or relevance `no`. A small change at the system boundary or for a quality requirement (OAuth, LDAP login, TLS for mail) is relevant however little code it takes. See `example-spring-petclinic.md` for what people recognize as decisions.

- One candidate (= one commit) can hold several decisions (Spring Boot introduced **and** XML configuration removed), or none (a dependency cleanup). Split by what was decided, not by file.
- Several candidates can be one decision (JDBC, JPA and Spring Data built up over several commits; a major upgrade via milestones to the release). Put the decision in the candidate where it is taken (where the code actually switches; for an upgrade, the first commit on the new major). The decision is dated by that commit. Add preparation before it and completion after it in `also_candidates` and take their signal ids as well. Their signals count as covered there: the other candidate needs no decision for them (write `decisions: []` with a skip reason such as "part of the decision in C0097" if nothing else is left). A commit of an `also_candidates` entry becomes quotable once one of its signals is in the decision.
- A re-introduction after a removal (a library removed and put back) is its own decision; the script links the two. Exception: a change backed out and re-applied within days ("Backed out changeset", then the same change again) is one decision: put it in the commit that stays, the back-out and the first attempt in `also_candidates`.
- `reverted` needs a removed signal or a version downgrade of a dependency (an upgrade taken back).
- Hashes of other version control systems in messages (Subversion revisions, Mercurial changesets) do not exist in Git: pointers, like issue keys.
- Signals that are not part of any decision go into `skipped_signals`, with one `skip_reason` for the candidate (e.g. "test and plugin housekeeping").
- **A version upgrade is not an architecture decision**, not even a major one (Hibernate 3.5 to 4.2, Spring Boot 2 to 3), and neither is its back-out. The decision is when a technology is adopted, replaced or removed. Give upgrades `decisions: []`; an upgrade that forces a real change of approach (a new programming model, a removed module) is a decision about that change, with its own signals. The validator sets any decision whose evidence is only version changes to relevance `no`.
- Relevance `no` is for a decision that is real but not architectural (a library swapped for an equal one). Do not make decisions out of noise just to fill the list.
- A prototype or side project that is later deleted wholesale gets few decisions: the ones that carried over into the main code, and its removal. Do not classify every library of a throwaway.
- `reverted` means the decision is taken back as a whole. A later commit that removes only part of it, or replaces it with something else, is `changed`.
- Changes to the analysed repository that are not part of the project itself (demo setups, a fork owner's tooling added later) get relevance `no` or `decisions: []`, unless they change the product's build or code. Better still, leave them out of the walk with `--until`.
- Use the links: a candidate that removes what an earlier one introduced is usually `reverted` (the decision is taken back) or `changed` (replaced by something else, e.g. JSP to Thymeleaf).

## Line format

The example is made up (an order service in some shop), so it does not anchor you on a real answer.

```json
{"candidate": "C0042",
 "decisions": [
  {"signals": ["a1b2c3d:2", "a1b2c3d:5", "a1b2c3d:6"],
   "also_candidates": [],
   "title": "Service layer `OrderService` removed, controllers call repositories directly",
   "category": "structure",
   "change": "reverted",
   "relevance": "yes",
   "relevance_why": "Removes a whole layer between web and data access.",
   "reversibility": "expensive",
   "reversibility_why": "All controllers and their tests now depend on the repositories.",
   "adr": {
     "decision":     {"status": "found", "signals": ["a1b2c3d:5"], "quotes": []},
     "context":      {"status": "partial", "quotes": [{"source": "message", "commit": "a1b2c3d", "text": "The facade only forwarded calls"}]},
     "rationale":    {"status": "partial", "quotes": [{"source": "file", "commit": "a1b2c3d", "path": "README.md", "lines": "40-41", "text": "Each aggregate owns its repository …"}]},
     "alternatives": {"status": "missing"},
     "consequences": {"status": "partial", "quotes": [{"source": "diff", "commit": "a1b2c3d", "path": "src/main/java/shop/OrderController.java", "text": "// transactions now start in the repository"}]}
   },
   "questions": {
     "decision": null,
     "context": "Which problems did the OrderService facade cause before it was removed in a1b2c3d?",
     "rationale": "Why was the facade removed rather than given real business logic?",
     "alternatives": "Was keeping the service layer considered, and why was it rejected?",
     "consequences": "Where do transactions spanning several aggregates start now?"
   }}
 ],
 "skipped_signals": ["a1b2c3d:1"],
 "skip_reason": "test library bump"}
```

A candidate without any decision: `{"candidate": "C0043", "decisions": [], "skipped_signals": [...], "skip_reason": "..."}`.

## Fields

| Field | Values | Note |
|---|---|---|
| `signals` | ids from the batch | the evidence; the script copies files, lines, commit and date from step 1 |
| `title` | one line, max 160 characters | what was decided, not what the commit did ("Packaging changed from war to jar", not "Update pom") |
| `category` | `technology`, `structure`, `data`, `quality`, `operations`, `build` | `quality` = behaviour and quality (caching, transactions, validation, tests) |
| `change` | `introduced`, `changed`, `reverted` | `reverted` needs at least one removed signal |
| `relevance` | `yes`, `maybe`, `no` + `relevance_why` | interpretation, one sentence |
| `reversibility` | `cheap`, `expensive` + `reversibility_why` | interpretation, one sentence, concrete ("touches schema in three databases") |
| `adr` | five fields, see below | required for relevance `yes` and `maybe`; leave out for `no` |
| `questions` | one question per field that is not `found` | required for relevance `yes` and `maybe`; leave out for `no` |

## ADR readiness: quotes only

For each of the five fields, could someone write that part of an ADR **from the repository alone**?

| Field | Question |
|---|---|
| `context` | Is the situation and the problem that led to the decision stated? |
| `decision` | Is it clear what was decided (not only what changed in the files)? |
| `rationale` | Is it stated why? |
| `alternatives` | Are options named that were considered and rejected? |
| `consequences` | Are accepted consequences and trade-offs named? |

Status: `found` (the repository says it clearly), `partial` (it says something, but not enough), `missing` (it says nothing). `found` and `partial` need at least one quote; `decision` may instead be backed by `signals` (the diff shows what was decided, e.g. `OrderService.java` deleted). **A field without a valid quote counts as `missing`, whatever you write.**

- `found` means a reader learns the answer to the field's question from the quotes alone, without guessing. `partial` means the quotes touch the question but leave an obvious gap (the reason for one part of a change, a hint at a problem without naming it). When in doubt, `partial`: the question that follows is the useful output.
- `decision` backed only by signals is `found` when the signals show the decision unambiguously (a whole layer deleted), `partial` when they show a change whose intent is unclear (a Dockerfile deleted along with other things).
- A message like "moved from Jetty to Tomcat" names the previous option: that is context, not an alternative that was considered and rejected. `alternatives` needs the repository to say an option was weighed.
- The commit subject alone ("Convert to jar with thymeleaf") names what changed. It can back `decision`; for the other fields it is at most `partial`, and the validator counts it so.
- The same quote may back two fields (a one-line message often gives context and decision at once), but only where it really answers both questions.

Quote sources:

```json
{"source": "message", "commit": "83ff9a5", "text": "..."}
{"source": "file", "commit": "83ff9a5", "path": "README.md", "lines": "12-14", "text": "..."}
{"source": "diff", "commit": "83ff9a5", "path": "src/main/java/.../CacheConfig.java", "text": "..."}
```

- `commit` is a commit of the decision's evidence, or any commit a merge among them brought in. The batch lists at most 20 merged messages; see all with `git log --format='%h %s' <hash>^1..<hash>`. For the worktree pseudo-commit use `"commit": "WORKTREE"` with `source: file` (reads the working tree); its own message is not quotable.
- `diff`: text in the added or removed lines of that file in that commit (for a merge commit, against its first parent: look it up with `git diff <hash>^1 <hash> -- <path>`, not `git show`, which prints a combined diff), e.g. a comment the commit deleted ("Cache could be disabled in unit test."). No line range needed.
- `file`: any file in the tree at that commit (README, docs, ADRs, code comments, build files). `lines` is the 1-based line range in that file at that commit; the quote must lie within it. Look it up with `git show <commit>:<path>` (with line numbers, e.g. piped into `cat -n`).
- XML and other configuration may be quoted verbatim including its tags (`<property name="changeLog" value="..."/>`).
- `text` is **verbatim**. Whitespace and line breaks may differ; a quote may also run across comment markers at line starts (`*`, `//`, `#`) and inline HTML or XML tags, which the validator takes out of the source. Nothing else may differ. Shorten only with `…` between verbatim parts. Never reword, translate, fix typos or merge sentences.
- Allowed: commit messages, diffs, files at that commit. A fact stated only in a message without any signal (e.g. "keeping the Java 17 baseline") cannot become a decision of its own; quote it in the decision it belongs to. An issue or pull request number (`#164`) or a URL in a file is a pointer: its content is not in the repository and is not used. Quote the sentence around it if that says something.
- Not allowed: alternatives or consequences from general knowledge ("typical alternatives would be …"), motives inferred from the change, rationales "that are likely". If the repository does not say it, the field is `missing`. The finding that the repository does not say it is the useful result.

The verdict is computed by the script (rules in `signals.yaml` under `readiness`): `adr-ready` only when all five are found, `needs-input` when the decision is found, `not-reconstructable` otherwise. Do not write a verdict.

## Questions

For every field that is `partial` or `missing`, write one question for a person who might know (former maintainers, the team). Make it concrete: name the commit, the class, the technology. ("Why was the `OrderService` facade removed in a1b2c3d, and was keeping it considered?") These questions feed an ADR interview; generic questions ("Why was this done?") are useless. Set `null` for `found` fields.

## Before you hand over

- Every candidate of the batch appears once; every decision has at least one signal of its own candidate or of an `also_candidates` entry.
- Every quote is copied, not typed from memory. When unsure, open the source and copy again.
- When you check one batch with `--only`, signals that a decision in another batch takes via `also_candidates` show up as a warning; list them in `skipped_signals` with "part of the decision in Cxxxx". The full validation without `--only` sees all batches.
- Run `validate.py`; it rejects unknown signals, wrong enums, evidence you wrote yourself, and any quote that does not occur verbatim in its source. Fix the classification, never the evidence.
