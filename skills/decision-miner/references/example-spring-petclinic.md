# Worked example: Spring PetClinic

What "architecture-relevant decision" means, shown on a small, well-known application, and a baseline for a run of the miner.

Repository: `innoq/spring-petclinic-agentic`, a fork of `spring-projects/spring-petclinic` with full history (1054 commits, 924 on the first-parent line, 2009 to 2026).

## Human baseline: what people recognize in today's PetClinic

Source: a workshop board by Markus Harrer, "A small web application Spring PetClinic: which architecture-relevant decisions do you see here?", with a screenshot, container, component and deployment diagrams and a code excerpt (`PetController`). Participants put sticky notes where they saw a decision. Read from a photo of the board, so small notes may be misread.

A run on the PetClinic should date each row ("introduced in commit X" or "present since the first commit") or say why it cannot (no trace in the repository). Write the answer as `baseline.json` (see SKILL.md); the report shows it in the assessment.

| Category | Possible architecture decision | Where people saw it |
|---|---|---|
| Style | Monolith | component diagram |
| | Web application | screenshot |
| | Server-side rendering | code excerpt, deployment diagram |
| | REST | code excerpt |
| Technology | Spring Framework instead of Java EE | screenshot |
| | Bean Validation (JSR 380) | code excerpt |
| Pattern | MVC | code excerpt |
| | Repository pattern | component diagram |
| | Constructor-based dependency injection | code excerpt |
| | Stereotype annotations (`@Controller`) | code excerpt |
| Structure | Layers | component diagram |
| | No business layer, logic directly in the controller | component diagram |
| | Packages by domain (`owner`, `vet`) | code excerpt |
| | Domain objects defined as entities | component diagram |
| Data | Relational database | deployment diagram |
| | ACID, RDBMS | container diagram |
| | Database-specific SQL? | deployment diagram |
| Operations | HTTPS/TLS | container diagram |
| | Database replication | deployment diagram |
| | Containerization | deployment diagram |
| | CI/CD? | deployment diagram |
| Other | Product design | screenshot |
| | Architecture documentation exists | component diagram |

Notes:

- A question mark means the participants were unsure themselves. Good test cases: the miner shows the evidence or says there is none.
- **"No business layer" is the key row.** The history shows the service layer introduced in 2013 (`c9c8c4e` adds `ClinicService`, `a994785` makes all controllers use it) and removed in 2016 (`83ff9a5`). Today's code and the board only show its absence.
- Some rows leave no trace in the repository (HTTPS/TLS, replication, product design). The miner reports them as "not found in the repository" and does not guess. This is the limit "decisions without a trace" made concrete.
- The miner finds decisions people did not name (caching with ehcache, profiles for several databases, the build tool, native image). That difference is part of the example: humans see what the pictures show, the history shows what changed.

## Validation table

Found by hand from commit messages and deleted files, then checked against a miner run (03.12.2026). Corrections from the run are marked.

| Date | Commit | Expected decision | Run |
|---|---|---|---|
| 2013-01 | several | JDBC, JPA and Spring Data side by side, switchable by bean profiles | `repository_impls` per technology, `profiles`, `spring-data-jpa` |
| 2013-01-14 | `9a77b56` | Bootstrap for CSS | `org.webjars:bootstrap` added |
| 2013-01-17 / 2013-02-12 | `c9c8c4e`, `a994785` | Service layer introduced | **corrected:** `ClinicService` and the `service` package come in `c9c8c4e` (2013-01-17); `a994785` only routes all controllers through it and leaves no signal |
| 2013-02-14 | `0c09ec3` | Caching with ehcache (`@Cacheable`) | caching annotations and `net.sf.ehcache:ehcache` added; removed 2017-02-02 (`c7657df`) and put back by the merge of 2017-02-17 |
| 2016-04-04 | `7dcf82a` | Bootstrap 3 | **not a decision:** a major upgrade of a CSS framework already in use (`bootstrap` 2 to 3 in `bower.json`); the decision for Bootstrap is 2013-01-14 |
| 2016-06-17 | `a6e81a5` | Spring Boot | Boot parent and starters added, XML configuration, `web.xml`, JDBC and JPA variants removed; `85a2be1` (2015-07-25) added only the `spring-boot-starter` jar and is earlier evidence, not the decision |
| 2016-11-10 | `e38a9fe` | JSP to Thymeleaf, packaging war to jar | JSP and tag files removed, templates and starter added, packaging `war` to `jar` |
| 2016-11-10 | `83ff9a5` | Aggregate-oriented domain, `ClinicService` deleted | packages by domain, `service` package and `@Service` removed: **linked to the introduction in `c9c8c4e`** |
| 2024-11-05 | `a50bfb6` | Gradle build added next to Maven | **corrected:** `build.gradle` and the wrapper come in `4df621b` (2021-05-10, "Make build work with Gradle"); `a50bfb6` adds the Gradle CI workflow |
| 2025-11-22 | `37d5315` | Spring Boot 4 | **not a decision:** a version upgrade (major change in `684adfe`, 2025-10-14, release in `37d5315`); upgrades are not architecture decisions, the miner lists them as not relevant |
| 2025 to 2026 | several | Native image support | native hints, GraalVM build tools; first native setup `f53e0d0` (2022-10-16) |

Expected ADR readiness (checked by hand): the repository has no ADRs and most messages are short, so most decisions are `needs-input`.

- `83ff9a5` "Modularize and migrate to aggregate-oriented domain": context and rationale `partial` (the message explains aggregates, the `Integer petId` instead of a `Pet` reference, and says the app is "now almost ready to migrate to multiple services"). That the service layer is removed is visible only in the diff. Alternatives `missing`, consequences `partial` at most.
- `e38a9fe` "Convert to jar with thymeleaf": decision `found` from message and diff, everything else `missing`.
- `a6e81a5` "#164 Spring Boot version of Petclinic …": decision `found`, rationale `missing`, issue #164 listed as a pointer only.

This is the point for the training: the history shows what changed, rarely why, and almost never what was rejected.

## Worktree check

A worktree where a coding agent added appointment notifications without guidance. Expected candidates: a new `email` field and schema changes, `spring-boot-starter-mail`, `spring.mail.*` keys, a new `notification` package or service, sending in or after the request, error handling, scheduling annotations.
