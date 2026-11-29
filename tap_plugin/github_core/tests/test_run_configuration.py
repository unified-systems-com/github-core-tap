"""Run-configuration declarations and seeds (TAP 0.6.0; req-github-core-collector-12, req-github-core-sbom-attestations-16).

Core refuses to run a collector whose class declares no run-configuration choice, and a
NOT_CONFIGURABLE collector runs only against the one configuration its plugin seeds
(req-tap-cares-runconfig-schema, req-tap-cares-runconfig-seed-guard-2).
"""

from __future__ import annotations

import pytest
from django.apps import apps
from tap_plugin.github_core.collectors.github_collector.collector import GithubCollector
from tap_plugin.github_core.collectors.sbom_attestation_collector.collector import SbomAttestationCollector

from tap_cares.registry import collector_registry
from tap_cares.run_configuration import check_declaration
from tap_cares.seed_guard import configuration_bundles, read_bundles, seed_problems

_KEYS = {
    "github_core:github_core": GithubCollector,
    "github_core:github_core_sbom_attestations": SbomAttestationCollector,
}


def _plugin():
    return apps.get_app_config("github_core")


@pytest.mark.parametrize("cls", [GithubCollector, SbomAttestationCollector], ids=lambda c: c.__name__)
def test_each_collector_is_not_configurable_and_runs_one_at_a_time(cls):
    declaration = check_declaration(cls)
    assert declaration.configurable is False
    assert cls.OVERLAP_WITHIN_CONFIGURATION is False
    assert cls.OVERLAP_ACROSS_CONFIGURATIONS is False


def test_the_registered_keys_are_the_two_collectors():
    owned = {k for k in collector_registry.keys() if k.startswith("github_core:")}
    assert owned == set(_KEYS)
    for key, cls in _KEYS.items():
        assert collector_registry.get(key) is cls


def test_the_plugin_seeds_exactly_one_not_configurable_configuration_per_collector():
    plugin = _plugin()
    assert configuration_bundles(plugin) == ["run_configuration"]
    picture = read_bundles([plugin])
    assert {c for c, _ in picture.configurations.values()} == {"not_configurable"}
    configured = sorted(endpoint["key"]["collector_registry"] for _, endpoint, _ in picture.configures)
    assert configured == sorted(_KEYS)
    assert picture.schedule_targets == []
    assert seed_problems([plugin]) == []
