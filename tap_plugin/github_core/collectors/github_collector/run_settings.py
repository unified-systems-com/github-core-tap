"""The github_core collector's run configuration: what a run collects, in GitHub's own terms.

Spec: specs/spec-github-core-v0.md (req-github-core-run-configuration), under core's
tap_cares/specs/spec-tap-cares-run-configuration.md.

Until github_core 0.16 the collection scope (`owner`, `repos`) and `initial_run_limit` rode in the
credential envelope, the one channel a collector had. They are run settings, not what a liveness
check needs to reach GitHub and authenticate, so they live here now and the envelope refuses them
(`secret.MOVED_TO_RUN_CONFIGURATION`). One configuration is one observation series: two
configurations can watch two accounts with two envelopes on one grid.

The schema is in core's form-safe subset (no `anyOf`; the scope is a `oneOf` whose options share
the `by` discriminator), and every setting is required: nothing is inferred from a missing field.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from jsonschema import Draft202012Validator

#: Raised when the schema shape changes; a change that needs one ships a CONFIG_MIGRATIONS step.
SCHEMA_VERSION: Final[int] = 1

_ACCOUNT_LOGIN_PATTERN = r"^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?$"
_OWNER_REPO_PATTERN = r"^[^/]+/[^/]+$"

#: How the scope is chosen. The values are the `by` discriminator of the scope's `oneOf`.
BY_ACCOUNT: Final[str] = "account"
BY_ACCOUNT_REPOSITORIES: Final[str] = "account_repositories"
BY_REPOSITORIES: Final[str] = "repositories"


def _owner(description: str) -> dict[str, Any]:
    return {"type": "string", "title": "Account", "pattern": _ACCOUNT_LOGIN_PATTERN, "description": description}


def _repos(description: str) -> dict[str, Any]:
    return {
        "type": "array",
        "title": "Repositories",
        "minItems": 1,
        "items": {"type": "string", "pattern": _OWNER_REPO_PATTERN, "minLength": 3},
        "description": description,
    }


_OWNER_SELECTS = (
    "Login of the GitHub organization or user whose repositories are the collection scope. The "
    "collector enumerates the account's repositories (organization first, user fallback) and "
    "records the enumeration on the run. It also SELECTS the App installation a run authenticates "
    "as: an App installed into several accounts must be told which one, or it would collect one "
    "account's repositories under another's name."
)

#: The collector's CONFIG_SCHEMA (req-tap-cares-runconfig-schema-1).
GITHUB_RUN_CONFIGURATION_SCHEMA: Final[dict[str, Any]] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://unified-systems-com.github.io/github-core-tap/schemas/github_collector_run_configuration.schema.json",
    "title": "GitHub Core collector run configuration",
    "description": (
        "What one run of the GitHub Core collector collects. The credential, and the API base URL it "
        "is sent to, stay in the envelope the configuration's secret_ref names."
    ),
    "type": "object",
    "additionalProperties": False,
    "required": ["scope", "initial_run_limit"],
    "properties": {
        "scope": {
            "title": "Collection scope",
            "description": (
                "Which repositories a run collects: every repository of one account, the named "
                "repositories of one account, or named repositories with no account."
            ),
            "oneOf": [
                {
                    "type": "object",
                    "title": "Every repository of one account",
                    "additionalProperties": False,
                    "required": ["by", "owner"],
                    "properties": {
                        "by": {"const": BY_ACCOUNT},
                        "owner": _owner(_OWNER_SELECTS),
                    },
                },
                {
                    "type": "object",
                    "title": "Named repositories of one account",
                    "additionalProperties": False,
                    "required": ["by", "owner", "repos"],
                    "properties": {
                        "by": {"const": BY_ACCOUNT_REPOSITORIES},
                        "owner": _owner(_OWNER_SELECTS),
                        "repos": _repos(
                            "Explicit `owner/repo` targets: an include-filter over the account's "
                            "enumerated repositories. The account surfaces (its settings, secrets, "
                            "packages, installations) are still read."
                        ),
                    },
                },
                {
                    "type": "object",
                    "title": "Named repositories, no account",
                    "additionalProperties": False,
                    "required": ["by", "repos"],
                    "properties": {
                        "by": {"const": BY_REPOSITORIES},
                        "repos": _repos(
                            "Explicit `owner/repo` targets that ARE the scope, with no account "
                            "enumeration: a single-repository token or a personal App is a valid "
                            "starting point (github-core#139). An App credential must then have "
                            "exactly one installation; with several, the run is refused rather than "
                            "guessing which account it means."
                        ),
                    },
                },
            ],
        },
        "initial_run_limit": {
            "type": "integer",
            "title": "Initial run limit",
            "minimum": 1,
            "description": (
                "How many of each repository's latest workflow runs to seed on its first "
                "collection. Later runs read what is new since the previous one."
            ),
        },
    },
}


class GithubSettingsError(ValueError):
    """The configuration's settings do not fit the schema. The message names each failing field."""


@dataclass(frozen=True, slots=True)
class GithubRunSettings:
    """One run's settings, validated."""

    by: str
    #: The account (`by` account / account_repositories), else None.
    owner: str | None
    #: Explicit `owner/repo` targets: the include-filter with an owner, the scope without one, empty
    #: for a whole account.
    repos: tuple[str, ...]
    initial_run_limit: int


def github_run_settings(settings: Mapping[str, Any]) -> GithubRunSettings:
    """Validate a configuration's settings against the schema and return them typed.

    Core validates a configuration before a run starts (req-tap-cares-runconfig-self-test-2); this
    is the collector's own check at the point it reads them, so a caller that hands it settings
    directly (a test, a future entry point) gets the same refusal rather than a KeyError.
    """
    validator = Draft202012Validator(GITHUB_RUN_CONFIGURATION_SCHEMA)
    errors = sorted(validator.iter_errors(dict(settings)), key=lambda e: (list(e.absolute_path), e.message))
    if errors:
        detail = "; ".join(
            f"settings.{'.'.join(str(p) for p in e.absolute_path) or '(root)'}: {e.message}" for e in errors
        )
        raise GithubSettingsError(f"the github_core run configuration's settings do not fit its schema: {detail}")
    scope = settings["scope"]
    owner = scope.get("owner")
    return GithubRunSettings(
        by=str(scope["by"]),
        owner=str(owner) if owner else None,
        repos=tuple(str(r) for r in scope.get("repos", ())),
        initial_run_limit=int(settings["initial_run_limit"]),
    )
