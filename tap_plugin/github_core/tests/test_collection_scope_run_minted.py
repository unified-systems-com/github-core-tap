"""The collection scope is a run-minted type: core stamps it, and the run inspection lists it.

One whole run against the fake GitHub estate, through core's `run_collection`, then core's own
read of what the run minted (`tap_cares.services.run_inspect.inspect_runs`, the service behind the
`cares.run.inspect` agent tool). github-core Issue# 288 was that read failing on any instance with
this plugin installed, because core once took a field named `run_id` as the mark of a run-minted
type and GitHub's integer run id carries that name on two other types. From tap 0.10 the mark is
the `RunMinted` mixin, which only the scope inherits.
"""

from __future__ import annotations

import pytest
from tap_plugin.github_core.collectors.github_collector import collector as collector_module
from tap_plugin.github_core.collectors.github_collector.collector import GithubCollector
from tap_plugin.github_core.collectors.github_collector.graphql_client import GithubGraphQLClient
from tap_plugin.github_core.models.actions_artifact import ActionsArtifact
from tap_plugin.github_core.models.collection_scope import CollectionScope
from tap_plugin.github_core.models.github_actions_run import GithubActionsRun

from tap.pytest_harness import isolated_registry
from tap_cares.registry import collector_registry
from tap_cares.runs import is_run_minted
from tap_cares.services import run_collection
from tap_cares.services.run_inspect import inspect_runs
from tap_grid.services import create_node

from .fake_estate import config_repo, fake_rest, register, serve_envelope


def test_only_the_scope_is_run_minted() -> None:
    assert is_run_minted(CollectionScope)
    # GitHub's own integer run id keeps its name and means only what this plugin says.
    assert not is_run_minted(GithubActionsRun) and not is_run_minted(ActionsArtifact)


@pytest.mark.spec("req-github-core-collection-scope-1")
@pytest.mark.django_db(transaction=True, databases=["default", "search_readonly"])
def test_a_run_mints_one_scope_and_the_run_inspection_lists_it(monkeypatch: pytest.MonkeyPatch) -> None:
    with isolated_registry(collector_registry):
        fake = fake_rest()
        serve_envelope(monkeypatch, collector_module)
        monkeypatch.setattr(collector_module, "GithubClient", lambda **kw: fake)
        monkeypatch.setattr(GithubGraphQLClient, "fetch_config_layer", lambda self, login: ([config_repo()], []))
        monkeypatch.setattr(GithubGraphQLClient, "fetch_pull_request_layer", lambda self, login: ({}, []))
        job = run_collection(register(GithubCollector))
    job.refresh_from_db()
    assert (job.status, job.conclusion) == ("complete", "complete"), job.report

    # The collector sent no run field; core filled the stamp with the run's id.
    scope = CollectionScope.objects.get()
    assert scope.tap_run_id == job.entity_id

    # A workflow run and an artifact carrying GitHub's integer run id sit on the same grid.
    for entity_type, fields in (
        ("github_core__github_actions_run", {"full_name": "o/r", "run_id": 100}),
        ("github_core__actions_artifact", {"full_name": "o/r", "artifact_id": 7, "run_id": 100}),
    ):
        created = create_node(entity_type, fields)
        assert created.success, created.errors

    (run,) = inspect_runs(job_id=job.entity_id)
    assert run.run_id == job.entity_id
    assert run.minted_by_type == {"github_core__collection_scope": 1}
    (node,) = run.minted
    assert node["entity_id"] == str(scope.entity_id)
    assert node["entity_type"] == "github_core__collection_scope"
    # One scope per run: the run is the whole of the key.
    assert node["natural_key"] == str(job.entity_id)
