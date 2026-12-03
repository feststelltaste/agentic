# Signal catalogue

The rules themselves live in `signals.yaml` (readable, with provenance `[own]` and `[proxy]`). This file explains the four kinds of rules, what the Java and Spring catalogue covers, and how to add another ecosystem.

## The four kinds of rules

| Kind | What the script does | Fires when | Subject (for linking) |
|---|---|---|---|
| `files` | keeps the set of files over the walk (add, delete, rename) and counts files per rule, per `key` if the pattern has a `(?P<key>…)` group | the count goes from 0 to more (`introduced`) or from more to 0 (`removed`); with `collapse_nested`, only the topmost new or removed key | `files:<rule>[:<key>]` |
| `content` | counts matching lines in added and removed diff lines of matching files, as a running total | presence changes (0 to more, more to 0) or a jump: \|delta\| ≥ max(`jump.min_abs`, `jump.rel` × max(before, after)) | `content:<rule>` |
| `dependencies` | parses every `pom.xml` (dependencies, imported BOMs, plugins, parent, packaging), `build.gradle(.kts)` (dependencies, plugins, `war`) and `package.json` / `bower.json` at each commit that touches one, and compares the union | added, removed, major version changed, or pre-release to release of the same major; bumps within a major are only counted | `dep:<group>:<artifact>`, `dep:plugin:…`, `dep:packaging:<type>`, `dep:npm:<name>` |
| `config` | parses `application*.properties` and `*.yml`, keys reduced to `prefix_depth` segments | a prefix appears or disappears | `config:<prefix>` |

An introduction and a later removal of the same subject are linked by `candidates.py` (and, after classification, between decisions by `validate.py`). A removal followed by a new introduction is linked as `reintroduced`.

Noise filters: excluded paths (`scope.exclude`: generated, vendored, binary), overlong lines (`scope.max_line_length`), version bumps within a major, net-zero edits (a reformatted `@Service` line is one removed and one added line, delta 0), and candidates below `candidates.min_weight`.

## Java and Spring (filled)

| Signal | Rules |
|---|---|
| Dependency added, removed, major version changed | `dependencies.rules` (Spring Boot, starters, view technology, persistence and caching, test, native and container, build plugins) |
| Build tool or packaging changed | `files`: `maven_build`, `gradle_build`, `ant_build`, wrappers; `dep:packaging:*` from the pom and the Gradle `war` plugin |
| Package or module added, removed, moved | `files.java_package` (topmost package under `src/main/java`) |
| Stereotype or cross-cutting annotation count | `content`: `stereotype_*`, `transactional`, `cacheable`, `async`, `scheduled`, `events`, `profiles`, `java_config`, `field_injection`, `error_handling`, `security`, `mail` |
| Template or UI technology | `files`: `jsp_views`, `tag_files`, `thymeleaf_views`, `scss_styles`, `less_styles`, `npm_frontend`; `content`: `webjars`, `bootstrap_css` |
| Persistence and schema | `files`: `repository_impls`, `db_vendor`, `schema_sql`, `flyway`, `liquibase`, `config_profile`; `content`: `jpa_entities`, `jdbc_template`, `entity_manager`, `spring_data_repo` |
| Configuration | `config` prefixes with rules for `spring.datasource`, `spring.mail`, `spring.cache`, `spring.profiles`, … |
| Runtime and operations | `files`: `dockerfile`, `compose`, `kubernetes`, `ci_workflow`, `devcontainer`, `native_hints` |
| Test approach | `content`: `test_slices`, `testcontainers`; test dependencies |
| Spring XML to Java configuration | `files`: `spring_xml`, `web_xml`, `boot_app`; `content`: `java_config` |
| Documented decisions | `files.adr` (ADR folders) |

## Prepared for other ecosystems (not filled)

Add rules of the same four kinds to `signals.yaml`. Suggested starting points:

| Ecosystem | Dependencies | Files | Content |
|---|---|---|---|
| JavaScript / TypeScript | `package.json` (parsed already) | `next.config.*`, `vite.config.*`, `webpack.config.*`, `angular.json`, `src/pages/`, `src/app/` | `@Injectable`, `createSlice`, `useQuery`, `express()`, `@Controller` (NestJS) |
| Python | `pyproject.toml`, `requirements*.txt`, `Pipfile` (parser to add) | `manage.py`, `alembic/versions/`, `migrations/`, `app/api/` | `@app.route`, `APIRouter`, `models.Model`, `Celery(`, `@shared_task` |
| C# / .NET | `*.csproj` `PackageReference` (parser to add) | `Startup.cs`, `Program.cs`, `Migrations/`, `*.razor` | `[ApiController]`, `DbContext`, `AddScoped<`, `[Authorize]` |
| Go | `go.mod` (parser to add) | `cmd/*/main.go`, `internal/`, `migrations/` | `gin.New`, `http.HandleFunc`, `gorm.Model`, `sqlx.` |
| Kotlin / Spring | as Java; `build.gradle.kts` parsed already | `src/main/kotlin/` (copy `java_package` with `kotlin`) | as Java, with `.kt` in `files` |

Before trusting a new rule, run the miner on a repository you know and check that the rule fires where you expect and stays quiet elsewhere.
