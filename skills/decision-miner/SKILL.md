---
name: decision-miner
description: Experimental. Mine a repository's Git history for architecture decisions - when each came in, what it replaced, whether it was reverted, whether it is still in place, and whether an ADR could be written from the repository alone (context, decision, rationale, alternatives, consequences, each backed by verbatim quotes or marked missing with an open question). A deterministic script finds signals per commit (dependencies, build and packaging, packages, annotations, templates, persistence, config keys, operations files) and links introductions to removals; the model only names and classifies candidates; a validator rejects any evidence or quote that does not match the repository. Worktree mode lists the decisions in uncommitted and untracked changes of a spike. Output is one offline HTML page plus JSONL and CSV. Java and Spring filled. Use for "decision timeline", "why does the code look like this", "what was tried and removed", "which decisions did the agent make in this worktree", "ADR readiness".
---

# Decision Miner

**Status: experimental.**

One question: **when did which architecture-relevant decision enter this codebase, and is it still in place?** And for every decision a second one: **could someone write an ADR for it from the repository alone?**

Today's code shows what is there, not when it came, what it replaced or what was tried and removed. An agent that only reads the code cannot know that a layer it "should add" existed once and was removed on purpose. The miner reads the history and turns it into a list of decisions with evidence, sorted by impact, with how well each is documented.

Second use, same pipeline: **what did an agent decide silently in a worktree?** Run it inside the worktree and get the decisions it made without asking.

## Principles

- **Tool first, prompt second.** Signals, candidates, links, numbers and verdicts come from scripts. The model only names, groups and classifies what the scripts found, and picks quotes.
- **Facts and interpretation stay apart.** Evidence (commit, files, signal lines) is copied from step 1, never written by the model. Title, category, change, relevance and reversibility are marked as interpretation.
- **Never invent a rationale.** Every statement in an ADR field is a verbatim quote from a commit message or a file at that commit, checked by `validate.py`. If the repository does not say it, the field is `missing` and becomes a question for a person. Issue numbers are pointers; their content is not in the repository.
- **Every number has a provenance.** Rules, weights, thresholds, the verdict rule and the assessment levels live in `signals.yaml`, marked `[own]` or `[proxy]`. Change them there, not in a script, and say why.
- **Read-only.** No checkout, no commit, no index refresh (`GIT_OPTIONAL_LOCKS=0`). The output folder must lie outside the analysed repository; the scripts refuse otherwise.
- **State the limits** in every report. The page has its own section.

## Procedure

Scripts are in `<skill dir>/scripts`. They need `git`, Python 3.9+ and `PyYAML`; nothing is installed for you. Run them with `uv run --no-project --with pyyaml python -I <script> …` or `python3 -I <script> …` if PyYAML is present. Pick an output folder outside the repository, e.g. `../<repo>-decisions` or a scratch folder; look into it before writing if it exists.

0. **Trust the history first.** Run the `git-repo-trust-audit` skill on the repository, if it is available, and write its overall verdict in one or two sentences to `<out>/trust.md`. The page shows it; without it the page says the history is unchecked.
1. **Look at the rules.** Show `signals.yaml` to the human in short: which signals, which weights, the noise filters and the cap, and ask whether they fit this codebase. Check `scope.exclude` for vendored code that would produce false signals (a copied Bootstrap tree with its own `package.json`).
2. **Signals** (deterministic, about a second per 400 commits):

   ```
   signals.py history  --repo <repo> --out <out> [--since <date>] [--until <date>] [--paths <p>…] [--rev <rev>]
   signals.py worktree --repo <worktree> --out <out> [--base <commit>]
   ```

   `history` walks the first-parent line oldest first; a merge counts as one change, and the messages of the merged commits are kept for quoting. `worktree` treats everything between the base (default: merge base with `main` or `master`) and the working tree, untracked files included, as one pseudo-commit `WORKTREE`.
3. **Candidates:** `candidates.py --out <out> [--max N]`. Groups signals per commit, links introductions to removals and re-introductions of the same subject, drops candidates below the noise weight, caps what goes to the model (largest weight first, link partners of kept candidates are kept too) and writes `batches/batch-NN.md`.
4. **Classify** (model): for each batch, follow `references/classification.md` and write `classified/batch-NN.jsonl`. Batches are independent; with many batches, hand them to parallel workers if your agent can, each with the classification rules and its batch names. Classification stays agentic: the classifier must be able to run `git show` to look up messages, files and diffs, which a plain model API call cannot. Check each batch with `validate.py --out <out> --only <out>/classified/batch-NN.jsonl` and fix the classification until it passes.
5. **Validate:** `validate.py --out <out>`. Fails on any unclassified candidate, unknown or foreign signal, written evidence, invalid enum, missing question or **any quote that does not occur verbatim in its cited source at the cited commit and line range**. Fix the classification, never the evidence, and run it again until it reports 0 errors. Writes `decisions.jsonl` with computed verdicts and links.
6. **Select and compare** (model, optional, after validation, ids from `decisions.jsonl`; both go into the folded appendix of the page):
   - `assessment.json`: the 3 to 5 most telling findings, `{"findings": [{"decision": "D012", "field": "rationale", "why": "one sentence"}]}`. Excerpts are copied from the decision by the renderer; never write quotes here.
   - `baseline.json`, if there is a list of decisions people recognized (a workshop board, an architecture document; for the PetClinic `references/example-spring-petclinic.md`): `{"source": "...", "rows": [{"category": "...", "row": "...", "status": "dated" | "present since the first commit" | "not found", "decisions": ["D003"], "note": "..."}]}`. "not found" when the repository leaves no trace; do not guess.
7. **Render:** `render.py --out <out>` writes `decision-report.html` (the only report) and `decisions.csv`. It refuses when validation failed.
8. **Report** to the human: the repository level, the counts per verdict, the reverted decisions, how many candidates were cut, the link to the page, and the open questions as the useful result. On request only, `adr_draft.py --out <out> D012` writes a draft ADR from the quotes of an `adr-ready` decision; for any other decision it prints the open questions instead.

## ADR readiness

Five fields per decision (relevance `yes` or `maybe`), each `found`, `partial` or `missing`:

| Field | Question |
|---|---|
| Context | Is the situation and the problem that led to the decision stated? |
| Decision | Is it clear what was decided (not only what changed in the files)? May be backed by diff signals. |
| Rationale | Is it stated why? |
| Alternatives | Are options named that were considered and rejected? |
| Consequences | Are accepted consequences and trade-offs named? |

- A status other than `missing` needs at least one verified quote; without one the validator counts the field as `missing`.
- Every field that is not `found` gets one concrete question.
- The verdict is computed from the rule in `signals.yaml`. `adr-ready` means all five are `found`. `needs-input` means the decision is `found`. `not-reconstructable` means the decision itself is not clear.
- The repository level ("intent documented", "patchy", "lost") comes from the share of assessed decisions with a stated rationale. The page shows the rule.
- A short table at the top of the assessment shows each ADR field as a traffic light: green (held), yellow (partly held), red (not held), from (found + half of partial) / assessed decisions, thresholds in `signals.yaml` under `assessment.field_lights`.

## Output

```
signals.jsonl          one line per commit and signal: commit, date, author, kind, subject, change, files, matched lines
commits.jsonl          every walked commit: message, merged messages, files
candidates.jsonl       candidates sent to the model (with links, signals, bounded diff excerpt); candidates_cut.jsonl
batches/, classified/  model input and output per batch
decisions.jsonl        validated decisions: interpretation, evidence copied from step 1, five ADR fields with
                       verified quotes and references, verdict, open questions, pointers, links
decisions.csv          the same, flat, for spreadsheets and other tools
decision-report.html   the one page: decisions by impact with ADR traceability, appendix, method and limits; offline
validation.json        errors and warnings of the last validation
```

The page shows the essence: one line with the finding, the traffic-light table per ADR field, and the architecture decisions sorted by impact, each row with five dots (context, decision, rationale, alternatives, consequences: found, partial, missing) and its verdict; a click opens the verified quotes, the open questions and the links to earlier or later decisions. Below, folded: an appendix (telling findings, decisions introduced and later reverted, implicit decisions) and the method, history trust, human baseline and limits. Impact is derived from relevance and reversibility by the rule in `signals.yaml` and marked as interpretation. No timeline: in tests it confused more than it showed.

## Limits

- Squash merges and rewritten history hide when and by whom; run `git-repo-trust-audit` first.
- Decisions that leave no trace in the repository (organization, operations outside the repository, decisions to not do something) are not found.
- Signals are proxies: a jump in `@Service` count is a lead, not a finding. Dates are author dates of the first-parent commit that carries the change; a merge carries everything it merged.
- Relevance and reversibility are interpretation by the model.
- Rationale is only as good as the commit messages and files in the repository.
- Java and Spring rules are filled; other ecosystems are prepared in `references/signal-catalogue.md`, not filled.

## Related skills

- `git-repo-trust-audit`: before the miner; its verdict goes into the page.
- `repo-story`: builds every commit and writes the project's story; the miner builds nothing and only reads.
- `dependency-map`: same evidence style (typed entries, evidence per entry).
- `mikado-graph`: downstream, for a decision the team wants to change, to see how expensive undoing it is.
- `grill-me` or an ADR interview: the open questions are its input.
