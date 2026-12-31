"""Run configurations for tests (req-github-core-run-configuration).

Since github_core 0.16 both collectors read their settings from the run configuration core hands
them (`ctx.config.settings`) and their credential from the envelope its `secret_ref` names. A test
that calls `self_test` or `run` directly builds the `CollectorConfig` here; one that runs a whole
collection through `run_collection` creates a stored configuration with `create_configuration`.
"""

from __future__ import annotations

import uuid
from typing import Any

from tap_cares.collectors.config import CollectorConfig

#: The envelope every test configuration names, by the key the create-github-app skill writes.
ENVELOPE_REF = "github_core:collector"


def account_settings(owner: str = "acme", *, initial_run_limit: int = 10) -> dict[str, Any]:
    """Every repository of one account."""
    return {"scope": {"by": "account", "owner": owner}, "initial_run_limit": initial_run_limit}


def filtered_settings(owner: str, repos: list[str], *, initial_run_limit: int = 10) -> dict[str, Any]:
    """The named repositories of one account."""
    return {
        "scope": {"by": "account_repositories", "owner": owner, "repos": list(repos)},
        "initial_run_limit": initial_run_limit,
    }


def repos_settings(repos: list[str], *, initial_run_limit: int = 10) -> dict[str, Any]:
    """Named repositories with no account."""
    return {"scope": {"by": "repositories", "repos": list(repos)}, "initial_run_limit": initial_run_limit}


def github_config(settings: dict[str, Any] | None = None, *, secret_ref: str = ENVELOPE_REF) -> CollectorConfig:
    """The `CollectorConfig` a run of a configuration with these settings receives."""
    return CollectorConfig(
        collector_entity_id=uuid.uuid7(),
        collection_job_entity_id=uuid.uuid7(),
        run_configuration_entity_id=uuid.uuid7(),
        run_configuration_history_id=1,
        run_configuration_version=1,
        settings=account_settings() if settings is None else settings,
        secret_ref=secret_ref,
    )


def create_configuration(
    component: str = "github_core:github_core",
    settings: dict[str, Any] | None = None,
    *,
    secret_ref: str = ENVELOPE_REF,
) -> Any:
    """Store a configuration of `component` through core's configuration service, as an operator would."""
    from tap_cares.services import create_run_configuration

    return create_run_configuration(
        component=component,
        name=f"test configuration of {component}",
        settings=account_settings() if settings is None else settings,
        secret_ref=secret_ref,
        # Required on a collector configuration from tap 0.10; these keep retirement off.
        reconcile_authority=False,
        reconcile_budget=0,
    )
