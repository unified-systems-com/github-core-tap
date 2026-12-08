"""Run configurations (req-github-core-run-configuration, req-github-core-collector-12, req-github-core-sbom-attestations-16).

Since github_core 0.16 both collectors declare a CONFIG_SCHEMA. Their settings come from the run
configuration core hands them, their credential from the envelope its `secret_ref` names, and an
envelope that still carries a setting that moved is refused by name. The plugin seeds no
configuration and deletes the not_configurable ones 0.15 seeded (req-tap-cares-runconfig-mode-switch-1).
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar

import jsonschema
import pytest
from django.apps import apps
from tap_plugin.github_core import falsifiers as falsifiers_module
from tap_plugin.github_core.collectors.github_collector import collector as collector_module
from tap_plugin.github_core.collectors.github_collector import secret as secret_module
from tap_plugin.github_core.collectors.github_collector.collector import GithubCollector
from tap_plugin.github_core.collectors.github_collector.run_settings import (
    GITHUB_RUN_CONFIGURATION_SCHEMA,
    GithubSettingsError,
    github_run_settings,
)
from tap_plugin.github_core.collectors.github_collector.secret import (
    GITHUB_APP_SCHEMA,
    GITHUB_PAT_SCHEMA,
    GITHUB_SCHEMA,
    MOVED_TO_RUN_CONFIGURATION,
    SCHEMA_BY_KIND,
    configured_secret_ref,
    resolve_github_secret,
)
from tap_plugin.github_core.collectors.sbom_attestation_collector.collector import SbomAttestationCollector

from tap.pytest_harness import isolated_registry
from tap_cares import NOT_CONFIGURABLE
from tap_cares.collectors import CollectorBase
from tap_cares.exceptions import SecretValidationError
from tap_cares.registry import collector_registry, reconcile_collector_nodes, register_collector
from tap_cares.run_configuration import assert_config_schema, check_declaration, validation_errors
from tap_cares.seed_guard import configuration_bundles, read_bundles, seed_problems

from .fake_github import FakeGithub
from .run_config_support import (
    ENVELOPE_REF,
    account_settings,
    filtered_settings,
    github_config,
    repos_settings,
)

_KEYS = {
    "github_core:github_core": GithubCollector,
    "github_core:github_core_sbom_attestations": SbomAttestationCollector,
}
_OLD_SEEDS = {
    "github_core:github_core": "01a225ae-fd4f-7843-9d0e-a9bbc362c844",
    "github_core:github_core_sbom_attestations": "01a225ae-fd4f-750e-8a2d-e072f026ef14",
}
_FIXTURES = Path(__file__).parent / "fixtures"


def _plugin():
    return apps.get_app_config("github_core")


# ---------------------------------------------------------------------------
# Declarations (req-github-core-run-configuration-1)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("cls", [GithubCollector, SbomAttestationCollector], ids=lambda c: c.__name__)
def test_each_collector_is_configurable_and_runs_one_at_a_time(cls):
    declaration = assert_config_schema(cls)
    assert declaration.configurable is True
    assert declaration.schema_version == 1
    assert declaration.schema_id.startswith("https://unified-systems-com.github.io/github-core-tap/schemas/")
    assert dict(declaration.secret_kinds) == SCHEMA_BY_KIND
    assert cls.OVERLAP_WITHIN_CONFIGURATION is False
    assert cls.OVERLAP_ACROSS_CONFIGURATIONS is False


def _defaults(node: Any, path: str = "$") -> list[str]:
    """Every `default` keyword anywhere in a schema."""
    found: list[str] = []
    if isinstance(node, dict):
        if "default" in node:
            found.append(path)
        for key, value in node.items():
            found += _defaults(value, f"{path}.{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            found += _defaults(value, f"{path}[{i}]")
    return found


@pytest.mark.parametrize("cls", [GithubCollector, SbomAttestationCollector], ids=lambda c: c.__name__)
def test_no_setting_is_defaulted(cls):
    """Explicit over silent: a schema that defaults a setting invites a reader to fill it in."""
    assert _defaults(cls.CONFIG_SCHEMA) == []


def test_the_registered_keys_are_the_two_collectors():
    owned = {k for k in collector_registry.keys() if k.startswith("github_core:")}
    assert owned == set(_KEYS)
    for key, cls in _KEYS.items():
        assert collector_registry.get(key) is cls


class TestTheGithubSchema:
    """The three scope forms validate; anything else, and a missing setting, is refused."""

    @pytest.mark.parametrize(
        "settings",
        [
            account_settings("acme"),
            filtered_settings("acme", ["acme/app", "acme/lib"]),
            repos_settings(["notgeorge/samsite"]),
        ],
        ids=["account", "account_repositories", "repositories"],
    )
    def test_each_scope_form_is_accepted(self, settings):
        assert validation_errors(check_declaration(GithubCollector), settings) == []

    @pytest.mark.parametrize(
        "settings",
        [
            {"scope": {"by": "account", "owner": "acme"}},  # no initial_run_limit
            {"initial_run_limit": 10},  # no scope
            {"scope": {"by": "account"}, "initial_run_limit": 10},  # no owner
            {"scope": {"by": "repositories", "repos": []}, "initial_run_limit": 10},
            {"scope": {"by": "repositories", "repos": ["just-a-name"]}, "initial_run_limit": 10},
            {"scope": {"by": "account", "owner": "acme", "repos": ["acme/x"]}, "initial_run_limit": 10},
            {"scope": {"by": "account", "owner": "-bad-"}, "initial_run_limit": 10},
            {"scope": {"by": "everything"}, "initial_run_limit": 10},
            {**account_settings(), "initial_run_limit": 0},
            {**account_settings(), "collect_variables": True},
        ],
    )
    def test_a_bad_or_incomplete_setting_is_refused(self, settings):
        assert validation_errors(check_declaration(GithubCollector), settings)
        with pytest.raises(GithubSettingsError):
            github_run_settings(settings)

    def test_the_settings_read_back_typed(self):
        assert github_run_settings(account_settings("acme", initial_run_limit=25)) == (
            github_run_settings({"scope": {"by": "account", "owner": "acme"}, "initial_run_limit": 25})
        )
        typed = github_run_settings(filtered_settings("acme", ["acme/app"]))
        assert (typed.owner, typed.repos, typed.initial_run_limit) == ("acme", ("acme/app",), 10)
        typed = github_run_settings(repos_settings(["a/b"]))
        assert (typed.owner, typed.repos) == (None, ("a/b",))

    def test_no_field_is_secret_typed(self):
        text = json.dumps(GITHUB_RUN_CONFIGURATION_SCHEMA)
        assert '"writeOnly"' not in text and '"password"' not in text


# ---------------------------------------------------------------------------
# The envelope refuses what moved (req-github-core-run-configuration-3)
# ---------------------------------------------------------------------------


_APP = {"app_id": 1, "private_key": "pem"}
_CREDENTIAL_BY_KIND = {
    "github": {"pat": {"token": "ghp_x"}},
    "github_pat": {"token": "ghp_x"},
    "github_app": dict(_APP),
}


class TestMovedFieldsAreRefused:
    @pytest.mark.parametrize("kind", sorted(_CREDENTIAL_BY_KIND))
    @pytest.mark.parametrize("field", sorted(MOVED_TO_RUN_CONFIGURATION))
    def test_each_kind_schema_fails_at_the_moved_field(self, kind, field):
        value = {"owner": "acme", "repos": ["acme/x"], "initial_run_limit": 10}[field]
        with pytest.raises(jsonschema.ValidationError) as caught:
            jsonschema.validate({**_CREDENTIAL_BY_KIND[kind], field: value}, SCHEMA_BY_KIND[kind])
        assert list(caught.value.absolute_path) == [field]

    @pytest.mark.parametrize("kind", sorted(_CREDENTIAL_BY_KIND))
    def test_the_credential_alone_still_validates(self, kind):
        jsonschema.validate(_CREDENTIAL_BY_KIND[kind], SCHEMA_BY_KIND[kind])
        jsonschema.validate(
            {**_CREDENTIAL_BY_KIND[kind], "api_base_url": "https://ghe.example/api/v3"}, SCHEMA_BY_KIND[kind]
        )

    def test_the_three_schemas_are_the_ones_the_collector_declares(self):
        assert SCHEMA_BY_KIND == {
            "github": GITHUB_SCHEMA,
            "github_pat": GITHUB_PAT_SCHEMA,
            "github_app": GITHUB_APP_SCHEMA,
        }

    def test_resolving_an_envelope_that_still_carries_a_scope_names_it_and_where_it_went(self, monkeypatch):
        envelope = SimpleNamespace(
            kind="github_pat",
            data={"token": "ghp_x", "owner": "acme", "repos": ["acme/x"]},
            ref=SimpleNamespace(qualified=ENVELOPE_REF),
        )
        monkeypatch.setattr(secret_module, "resolve_secret", lambda ref: envelope)
        with pytest.raises(SecretValidationError) as caught:
            resolve_github_secret(configured_secret_ref(ENVELOPE_REF))
        message = str(caught.value)
        assert "'owner'" in message and "'repos'" in message
        assert "settings.scope.owner" in message and "settings.scope.repos" in message
        assert "acme" not in message  # names fields, never their values

    def test_a_self_test_against_such_an_envelope_is_misconfigured(self, monkeypatch):
        envelope = SimpleNamespace(
            kind="github",
            data={"pat": {"token": "ghp_x"}, "initial_run_limit": 10},
            ref=SimpleNamespace(qualified=ENVELOPE_REF),
        )
        monkeypatch.setattr(secret_module, "resolve_secret", lambda ref: envelope)
        result = GithubCollector.self_test(github_config(account_settings()))
        assert result.status.value == "misconfigured"
        assert any(c.code == "GITHUB_SECRET_VALID" and "initial_run_limit" in c.message for c in result.checks)

    def test_a_configuration_that_names_no_envelope_is_refused(self, monkeypatch):
        monkeypatch.setattr(secret_module, "resolve_secret", lambda ref: pytest.fail("no envelope may be resolved"))
        with pytest.raises(SecretValidationError, match="names no envelope"):
            configured_secret_ref("")
        result = GithubCollector.self_test(github_config(account_settings(), secret_ref=""))
        assert result.status.value == "misconfigured"

    def test_a_configuration_naming_another_plugins_envelope_is_refused(self, monkeypatch):
        monkeypatch.setattr(secret_module, "resolve_secret", lambda ref: pytest.fail("no envelope may be resolved"))
        with pytest.raises(SecretValidationError, match="scope 'other_plugin'"):
            configured_secret_ref("other_plugin:collector")
        assert configured_secret_ref("github_core:second_account").key == "second_account"


# ---------------------------------------------------------------------------
# Settings come from the configuration (req-github-core-run-configuration-2)
# ---------------------------------------------------------------------------


class TestSettingsFromTheConfiguration:
    def test_self_test_reads_the_scope_and_the_envelope_from_the_configuration(self, monkeypatch):
        resolved: list[str] = []

        def resolve(ref):
            resolved.append(f"{ref.scope}:{ref.key}")
            return SimpleNamespace(kind="github", data={"pat": {"token": "ghp_x"}}, ref=SimpleNamespace(qualified="x"))

        monkeypatch.setattr(collector_module, "resolve_github_secret", resolve)
        fake = FakeGithub({"/rate_limit": {"rate": {"used": 1, "limit": 5000}}, "/repos/acme/app": {"id": 1}})
        fake.answer("/orgs/acme/repos", [{"full_name": "acme/app"}])
        monkeypatch.setattr(collector_module, "GithubClient", lambda **kw: fake)
        result = GithubCollector.self_test(
            github_config(filtered_settings("acme", ["acme/app"]), secret_ref="github_core:second_account")
        )
        assert resolved == ["github_core:second_account"]
        codes = [c.code for c in result.checks]
        assert "GITHUB_OWNER_ACCESS:acme" in codes and "GITHUB_REPO_ACCESS:acme/app" in codes
        assert result.status.value == "ready", [(c.code, c.message) for c in result.checks]

    def test_self_test_refuses_settings_that_do_not_fit(self, monkeypatch):
        monkeypatch.setattr(collector_module, "resolve_github_secret", lambda ref: pytest.fail("settings come first"))
        result = GithubCollector.self_test(github_config({"scope": {"by": "account", "owner": "acme"}}))
        assert result.status.value == "misconfigured"
        assert [c.code for c in result.checks] == ["GITHUB_SETTINGS_VALID"]
        assert "initial_run_limit" in result.checks[0].message

    def test_a_run_aborts_on_settings_that_do_not_fit_before_resolving_any_envelope(self, monkeypatch):
        from tap_plugin.github_core.tests.run_context_support import report_context

        monkeypatch.setattr(collector_module, "resolve_github_secret", lambda ref: pytest.fail("settings come first"))
        config = github_config({"initial_run_limit": 10})
        ctx = report_context(GithubCollector, config)
        with pytest.raises(collector_module.GithubCollectorError, match="settings"):
            GithubCollector(config).run(ctx)
        assert [e["message_code"] for e in ctx.report.entries("error")] == ["SETTINGS_UNUSABLE"]

    def test_the_app_authenticates_as_the_configured_owner(self, monkeypatch):
        """The installation is chosen by the configuration's owner, not by anything in the envelope."""
        from tap_plugin.github_core.collectors.github_collector import auth as auth_module
        from tap_plugin.github_core.collectors.github_collector.auth import GithubAuth

        monkeypatch.setattr(auth_module, "mint_jwt", lambda app_id, key: "jwt")
        monkeypatch.setattr(
            auth_module,
            "list_installations",
            lambda base, jwt: [{"id": 1, "account": {"login": "acme"}}, {"id": 2, "account": {"login": "other"}}],
        )
        minted: list[int] = []
        monkeypatch.setattr(
            auth_module, "exchange_installation_token", lambda base, jwt, iid: minted.append(iid) or ("t", "")
        )
        GithubAuth(kind="github", data={"app": _APP}, api_base_url="https://api.github.com", owner="other").token()
        assert minted == [2]
        with pytest.raises(auth_module.GithubAppAuthError, match="names no `owner`"):
            GithubAuth(kind="github", data={"app": _APP}, api_base_url="https://api.github.com", owner=None).token()


# ---------------------------------------------------------------------------
# The falsifiers probe with the run's configuration (req-github-core-run-configuration-6)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestFalsifiersReadTheRunsConfiguration:
    """The lifecycle batch a falsifier judges names the configuration revision the run used."""

    def _configured(self) -> tuple[Any, int]:
        from tap_cares.models import RunConfiguration

        from .run_config_support import create_configuration

        with isolated_registry(collector_registry):
            register_collector(
                key="github_core",
                scope="github_core",
                cls=GithubCollector,
                name="GitHub Core Collector",
                description="fixture",
            )
            reconcile_collector_nodes()
            configuration = create_configuration(
                settings=filtered_settings("acme", ["acme/app"]), secret_ref="github_core:second_account"
            )
        history_id = (
            RunConfiguration.history.model.objects.filter(entity_id=configuration.entity_id)
            .latest("history_id")
            .history_id
        )
        return configuration, int(history_id)

    def _batch_stamped(self, configuration: Any, stamp: dict[str, Any]) -> str:
        """A real batch (the one that wrote the configuration), its metadata set as core stamps a lifecycle batch."""
        from tap_grid.models import Batch

        batch_id = configuration.entity.last_changed_batch_id
        Batch.objects.filter(entity_id=batch_id).update(metadata=stamp)
        return str(batch_id)

    def test_the_default_session_uses_the_recorded_revisions_envelope_and_owner(self):
        configuration, history_id = self._configured()
        batch_id = self._batch_stamped(
            configuration,
            {"run_configuration": {"entity_id": str(configuration.entity_id), "history_id": history_id, "version": 1}},
        )
        secret_ref, settings = falsifiers_module.run_configuration_of(batch_id)
        assert secret_ref == "github_core:second_account"
        assert (settings.owner, settings.repos) == ("acme", ("acme/app",))

    def test_a_batch_that_records_no_revision_is_refused_not_guessed(self):
        configuration, _ = self._configured()
        with pytest.raises(falsifiers_module.RunConfigurationUnreadable):
            falsifiers_module.run_configuration_of(self._batch_stamped(configuration, {}))

    def test_a_revision_whose_settings_do_not_fit_is_unreadable_not_a_crash(self):
        """A pre-0.16 revision (a not_configurable seed's `{}`) has no scope to probe under."""
        from tap_cares.models import RunConfiguration

        configuration, history_id = self._configured()
        RunConfiguration.history.model.objects.filter(history_id=history_id).update(settings={})
        batch_id = self._batch_stamped(
            configuration, {"run_configuration": {"entity_id": str(configuration.entity_id), "history_id": history_id, "version": 1}}
        )
        with pytest.raises(falsifiers_module.RunConfigurationUnreadable, match="cannot read"):
            falsifiers_module.run_configuration_of(batch_id)

    def test_the_default_session_is_bound_to_the_batch_being_judged(self, monkeypatch):
        """A bare falsifier's production factory reads the batch id at call time: no fixed ref, no guess."""
        seen: list[str] = []
        monkeypatch.setattr(
            falsifiers_module, "_default_session", lambda batch_id: seen.append(batch_id) or (FakeGithub(), None)
        )
        falsifier = falsifiers_module.RepositoryFalsifier()
        falsifier._begin_run("batch-one")
        falsifier._resolve_client()
        assert seen == ["batch-one"]


# ---------------------------------------------------------------------------
# Seeds (req-github-core-run-configuration-5, req-tap-cares-runconfig-mode-switch-1)
# ---------------------------------------------------------------------------


def test_the_plugin_seeds_no_configuration_and_the_guard_passes():
    plugin = _plugin()
    assert configuration_bundles(plugin) == []
    picture = read_bundles([plugin])
    assert picture.configurations == {}
    assert picture.configures == []
    assert picture.schedule_targets == []
    assert seed_problems([plugin]) == []


def test_the_bundle_deletes_the_two_seeds_0_15_shipped_under_a_new_batch_id():
    current = json.loads((Path(_plugin().path) / "grift" / "run-configuration.grift.json").read_text())
    old = json.loads((_FIXTURES / "run-configuration-0.15.grift.json").read_text())
    [batch] = current["batches"]
    assert batch["nodes"] == [] and batch["edges"] == []
    deleted = {n["entity_id"] for n in batch["deletes"]["nodes"]}
    assert deleted == set(_OLD_SEEDS.values()) == {n["entity"]["entity_id"] for n in old["batches"][0]["nodes"]}
    assert {n["entity_type"] for n in batch["deletes"]["nodes"]} == {"run_configuration"}
    assert batch["batch_entity"]["entity_id"] != old["batches"][0]["batch_entity"]["entity_id"]


class _WasNotConfigurable(CollectorBase):
    """The 0.15 declaration, so a test grid can hold what an upgraded one holds."""

    RUN_CONFIGURATION = NOT_CONFIGURABLE
    OVERLAP_WITHIN_CONFIGURATION: ClassVar[bool] = False
    OVERLAP_ACROSS_CONFIGURATIONS: ClassVar[bool] = False

    def run(self, ctx: Any) -> None:  # pragma: no cover - never run
        raise AssertionError


def _grid_that_ran_0_15() -> Any:
    """Seed both 0.15 not_configurable configurations as 0.15's own bundle did; return the bootloader.

    The fixture names the CARES dimension `tap.cares`, as core v0.7.1 declares it: tap#1659 renamed `tap_cares`
    keeping the Dimension node's id, so an upgraded grid's rows carry the same node under the new name, and a
    seed that spells the old name is refused on a current core.
    """
    from tap_auth.actors import BOOTLOADER, get_builtin_actor
    from tap_grid.grift import grift_import
    from tap_grid.seed_scope import plugin_seed_scope

    from tap_cares.models import RunConfiguration

    actor = get_builtin_actor(BOOTLOADER)
    with isolated_registry(collector_registry):
        for key in ("github_core", "github_core_sbom_attestations"):
            register_collector(key=key, scope="github_core", cls=_WasNotConfigurable, name=key, description="0.15")
        reconcile_collector_nodes()
        with plugin_seed_scope("github_core"):
            result = grift_import(
                json.loads((_FIXTURES / "run-configuration-0.15.grift.json").read_text()), actor=actor
            )
        assert not result.errors, result.errors
    assert set(
        RunConfiguration.objects.filter(entity_id__in=_OLD_SEEDS.values()).values_list("configurability", flat=True)
    ) == {"not_configurable"}
    return actor


def _seed_0_16(actor: Any) -> Any:
    from tap_plugins.seeding import seed_plugin

    with isolated_registry(collector_registry):
        register_collector(
            key="github_core",
            scope="github_core",
            cls=GithubCollector,
            name="GitHub Core Collector",
            description="0.16",
        )
        register_collector(
            key="github_core_sbom_attestations",
            scope="github_core",
            cls=SbomAttestationCollector,
            name="SBOM",
            description="0.16",
        )
        reconcile_collector_nodes()
        [outcome] = seed_plugin(_plugin(), actor=actor, bundle_name="run_configuration")
    assert not outcome.read_error
    return outcome.result


@pytest.mark.django_db(transaction=True, databases=["default", "search_readonly"])
def test_the_0_16_bundle_tombstones_both_0_15_seeds():
    """Imported by an actor that may delete, the bundle removes exactly the two configurations 0.15 seeded."""
    from tap_auth.actors import get_builtin_actor

    from tap_cares.models import RunConfiguration

    _grid_that_ran_0_15()
    result = _seed_0_16(get_builtin_actor("tap_test"))
    assert not result.errors, result.errors
    assert not RunConfiguration.objects.filter(entity_id__in=_OLD_SEEDS.values()).exists()


@pytest.mark.xfail(
    strict=True,
    reason=(
        "core gap at tap v0.6.4: req-tap-cares-runconfig-mode-switch-1 removes a not_configurable seed with a GRIFT "
        "`deletes` entry, but boot seeds plugins as tap_bootloader, whose role deliberately excludes grid.delete, so "
        "the import is refused ('actor lacks capability grid.delete') on a grid that ran 0.15. A fresh grid has "
        "nothing to delete and seeds cleanly. Strict: when core lets a plugin's seed delete its own seeds, this "
        "passes and the marker must go."
    ),
)
@pytest.mark.django_db(transaction=True, databases=["default", "search_readonly"])
def test_boot_can_seed_the_0_16_bundle_on_a_grid_that_ran_0_15():
    result = _seed_0_16(_grid_that_ran_0_15())
    assert not result.errors, result.errors
