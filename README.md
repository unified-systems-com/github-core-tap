# TAP GitHub Core

GitHub Actions deployment-plumbing models and the GitHub collector — account-scoped (an org or user's repositories, enumerated) or an explicit repo list.

> **Since v0.6.0 (github-core#76/#78):** repositories, refs and commits are emitted as the neutral
> `git_core__*` types from [git-core-tap](https://github.com/unified-systems-com/git-core-tap); this
> plugin keeps the GitHub hosting record (`HOSTS_REPOSITORY` → the neutral repository) and its own
> `commit_observation` (resolved logins, signature verdict). `git_core` must install before `github_core`.

## What This Plugin Owns

- Six v0 models: `github_account`, `github_repository`, `github_workflow`,
  `github_actions_run`, `github_actions_job`, `github_runner`
- Six v0 edge types: `OWNS_REPO`, `DEFINES_WORKFLOW`, `EXECUTES_WORKFLOW`,
  `RUNS_JOB`, `EXECUTED_ON_RUNNER`, `REFERENCES_RESOURCE`
- `github` secret kind (an App and/or a PAT, plus `api_base_url`; the legacy `github_pat` and
  `github_app` kinds still validate). The envelope holds the credential only.
- `GitHubCollector` — `CollectorBase` subclass; two-phase run (collection +
  link enrichment) against the scope its run configuration names: `owner` (enumerated, with
  `repos` as an optional include-filter) or a `repos`-only list (`req-github-core-org-scope`,
  `req-github-core-run-configuration`). The plugin seeds no configuration; create one (editor,
  API or a boot profile `configurations` entry) before the collector can run.
- Workflow YAML parser (`.github/workflows/*.yml|*.yaml`) using `PyYAML`

## What This Plugin Does Not Own

- AWS resource models — `plugins/aws_core/`
- Compliance artifacts and KSI scoreboard — `plugins/fedramp_20x_ksi/`
- Repository inventory beyond Actions plumbing (issues, PRs, branches,
  permissions, org-level data — non-goals for v0)
- Variables and secret references (deferred — see backlog requirement
  `req-github-core-backlog-references` in `specs/spec-github-core-v0.md`)
- Multi-attempt run observation (deferred — see backlog requirement
  `req-github-core-backlog-run-attempts`)

## Targets

- **git-serious** (`unified-systems-com`, account scope) — the product that pulls this plugin
  toward org-level collection; see `req-github-core-org-scope`.
- `notgeorge/samsite` (repo-list scope) — the original demo target, still supported as a
  `by: repositories` run configuration (until 0.16, the envelope's `repos`).

## Read First

- `specs/spec-github-core-reliability.md` — how every network call fails gracefully: taxonomy, retry within a budget, per-layer degradation, degradation-is-never-absence, and the recorded githubkit decision
- `specs/spec-github-core-v0.md` — full design spec (12 Proposed + 2 Backlog
  requirements; design rationale preserved for both backlog items)
- `tap_plugins/specs/spec-plugin-architecture.md` — plugin contract,
  `req-plugin-arch-python-deps` (github_core is the first proof of the uv
  workspace seam: see `plugins/github_core/pyproject.toml`)
- `tap_cares/specs/spec-tap-cares-secrets.md` — secret-kind validation
- `plugins/aws_core/specs/spec-aws-core-collector-v0.md` — sibling collector
  reference (prior art for `CollectorBase` subclass shape and manifest-driven
  collection)

## Plugin-Owned Python Dependency

`PyYAML>=6.0.2` is declared in `plugins/github_core/pyproject.toml` as a uv
workspace member. The root `uv.lock` resolves it; `uv sync --all-packages`
(run by `docker/entrypoint.sh`) installs it into the runtime venv.

## Validation

```
docker compose exec web uv run python -m tap_plugins.validate_plugin plugins/github_core
```
