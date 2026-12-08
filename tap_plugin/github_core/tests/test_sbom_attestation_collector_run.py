"""The collector class around the pipeline (req-github-core-sbom-attestations-4, -8, -10, -11, -12).

No database and no network: `submit_grift` is replaced by a recorder, the verifier and the lister are injected
(or, for the credential path, replaced where the collector builds them), and the settings are the run configuration's
(req-github-core-run-configuration).
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from tap_plugin.github_core.collectors.sbom_attestation_collector import collector as module
from tap_plugin.github_core.collectors.sbom_attestation_collector.collector import SbomAttestationCollector
from tap_plugin.github_core.collectors.sbom_attestation_collector.errors import (
    SbomAttestationError,
    VerifierUnavailable,
)

from tap_plugin.github_core.tests.run_context_support import report_context

from .run_config_support import ENVELOPE_REF, github_config

from .sbom_attestation_support import (
    DIGEST,
    IMAGE,
    CountingLister,
    RecordedVerifier,
    cdx,
    make_item,
    recorded_results,
    sbom_settings,
)
from .test_sbom_attestation_collector import EVIDENCE, PUBLISH


@pytest.fixture
def config_file():
    """The run configuration's settings, verifying with `gh` (the name is the 0.15 file's, kept for the diff)."""
    return sbom_settings(verifier="gh", subjects=[{"_description": "tap-web", "image": IMAGE, "digest": DIGEST}])


@pytest.fixture
def config_file_default_verifier(config_file):
    """The same settings verifying with sigstore_core, chosen explicitly (req-github-core-sbom-attestations-12)."""
    return {**config_file, "verifier": "sigstore_core"}


def _build(settings, verifier=None, lister=None, secret_ref=ENVELOPE_REF):
    class Collector(SbomAttestationCollector):
        pass

    Collector.verifier = verifier
    Collector.lister = lister
    config = github_config(settings, secret_ref=secret_ref)
    collector = Collector(config)
    # The run context core would hand the collector (req-tap-cares-run-report); the test drives `run(ctx)` with it.
    collector.ctx = report_context(Collector, config)  # type: ignore[attr-defined]
    collector.submitted = []  # type: ignore[attr-defined]
    collector._submit = lambda document, **kw: collector.submitted.append((document, kw))  # type: ignore[attr-defined,method-assign]
    return collector


def _all_diagnostics(collector) -> list:
    return [entry for level in ("info", "warn", "error") for entry in collector.ctx.report.entries(level)]


def _codes(collector, level):
    return [e["message_code"] for e in collector.ctx.report.entries(level)]


def test_a_run_submits_one_batch_through_the_context_with_the_default_abort(config_file):
    collector = _build(config_file, RecordedVerifier({DIGEST: recorded_results()}), CountingLister({DIGEST: 2}))
    collector.run(collector.ctx)
    (document, kwargs), = collector.submitted
    assert kwargs == {}  # on_rejection stays at its default, "abort"
    assert document["batches"][0]["batch_node"]["name"] == "SBOM vulnerabilities (verified attestations)"
    assert "SUBJECT_VERIFIED" in _codes(collector, "info") and "SBOM_BATCH_SUBMITTED" in _codes(collector, "info")
    assert _codes(collector, "warn") == [] and _codes(collector, "error") == []
    assert collector.ctx.report.summary.startswith("1 subject(s): 94 open, 0 resolved")


def test_an_attestation_outside_the_trust_list_is_a_warning_and_is_not_read(config_file):
    collector = _build(config_file, RecordedVerifier({DIGEST: recorded_results()}), CountingLister({DIGEST: 3}))
    collector.run(collector.ctx)
    assert _codes(collector, "warn") == ["ATTESTATIONS_NOT_ON_TRUST_LIST"]
    assert collector.ctx.report.entries("warn")[0]["message_data"]["listed"] == 3


def test_an_unobserved_listing_is_a_warning_not_a_zero(config_file):
    collector = _build(config_file, RecordedVerifier({DIGEST: recorded_results()}), CountingLister({DIGEST: None}))
    collector.run(collector.ctx)
    assert _codes(collector, "warn") == ["ATTESTATION_LISTING_UNOBSERVED"]


def test_a_refusal_aborts_loudly_and_submits_nothing(config_file):
    bad = make_item(cdx(2, []), EVIDENCE, cert={"issuer": "https://example.com"})
    collector = _build(config_file, RecordedVerifier({DIGEST: [bad]}), CountingLister({DIGEST: 1}))
    with pytest.raises(SbomAttestationError, match="Nothing was submitted"):
        collector.run(collector.ctx)
    assert collector.submitted == []
    assert _codes(collector, "error") == ["ATTESTATION_REFUSED"]


def test_a_revision_never_scanned_submits_nothing_and_says_so(config_file):
    items = [make_item(cdx(1, None), PUBLISH)]
    collector = _build(config_file, RecordedVerifier({DIGEST: items}), CountingLister({DIGEST: 1}))
    collector.run(collector.ctx)
    assert collector.submitted == []
    assert set(_codes(collector, "warn")) == {"CURRENT_REVISION_UNSCANNED", "NOTHING_TO_SUBMIT"}


@pytest.mark.parametrize(
    "settings",
    [{}, [], sbom_settings(subjects=[]), {k: v for k, v in sbom_settings().items() if k != "owner"}],
    ids=["empty", "not-an-object", "no-subjects", "no-owner"],
)
def test_missing_or_invalid_settings_abort_before_anything_is_verified(settings):
    verifier = RecordedVerifier({})
    collector = _build(settings, verifier, CountingLister({}))
    with pytest.raises(SbomAttestationError):
        collector.run(collector.ctx)
    assert verifier.calls == [] and _codes(collector, "error") == ["CONFIG_UNUSABLE"]


def test_a_trust_list_that_names_no_signer_aborts(config_file, tmp_path):
    empty = tmp_path / "signers.json"
    empty.write_text(json.dumps({"format": "tap-sbom-trusted-signers/1", "signers": []}))
    collector = _build(config_file | {"trusted_signers_path": str(empty)}, RecordedVerifier({}), CountingLister({}))
    with pytest.raises(SbomAttestationError):
        collector.run(collector.ctx)
    assert _codes(collector, "error") == ["CONFIG_UNUSABLE"]


class _Built:
    """Stands in for the pieces `run` builds from the credential, recording what each was given."""

    verifiers: list = []
    run_contexts: list = []
    clients: list = []
    auths: list = []
    refs: list = []

    class Verifier(RecordedVerifier):
        def __init__(self, *, token, run_context):
            super().__init__({DIGEST: recorded_results()})
            _Built.verifiers.append(token)
            _Built.run_contexts.append(run_context)


def _patch_credential(monkeypatch, token="stand-in-value-one"):
    _Built.verifiers, _Built.run_contexts, _Built.clients, _Built.auths, _Built.refs = [], [], [], [], []
    secret = SimpleNamespace(kind="github", data={"x": 1})
    monkeypatch.setattr(module, "resolve_github_secret", lambda ref: _Built.refs.append(f"{ref.scope}:{ref.key}") or secret)
    monkeypatch.setattr(module, "api_base_url", lambda data: "https://api.github.com")
    monkeypatch.setattr(module, "GithubAuth", lambda **kw: _Built.auths.append(kw) or SimpleNamespace(token=lambda: token))
    monkeypatch.setattr(module, "GhCliVerifier", _Built.Verifier)
    monkeypatch.setattr(module, "GithubClient", lambda **kw: _Built.clients.append(kw) or object())
    monkeypatch.setattr(module, "GithubAttestationLister", lambda client: CountingLister({DIGEST: 2}))


def test_without_injected_seams_the_collector_builds_them_from_the_collector_credential(config_file, monkeypatch):
    _patch_credential(monkeypatch)
    collector = _build(config_file, secret_ref="github_core:attestations")
    collector.run(collector.ctx)
    # The envelope the configuration names, authenticating as the configured owner (req-github-core-run-configuration-2).
    assert _Built.refs == ["github_core:attestations"]
    assert [kw["owner"] for kw in _Built.auths] == ["unified-systems-com"]
    assert _Built.verifiers == ["stand-in-value-one"]
    # gh's home is the run's scratch: the verifier is handed this run's context, never a directory of its own.
    assert _Built.run_contexts == [collector.ctx]
    assert _Built.clients and _Built.clients[0]["token"] == "stand-in-value-one"
    assert len(collector.submitted) == 1
    blob = json.dumps(_all_diagnostics(collector))
    assert "stand-in-value-one" not in blob and "stand-in-value-one" not in collector.ctx.report.summary


def test_a_credential_failure_aborts_without_echoing_secret_material(config_file, monkeypatch):
    _patch_credential(monkeypatch)

    def refuse(ref):
        raise module.SecretError("no envelope")

    monkeypatch.setattr(module, "resolve_github_secret", refuse)
    collector = _build(config_file)
    with pytest.raises(SbomAttestationError):
        collector.run(collector.ctx)
    assert _codes(collector, "error") == ["SECRET_UNUSABLE"] and collector.submitted == []


def test_a_missing_gh_aborts_with_verifier_unavailable_as_the_reason(config_file, monkeypatch):
    _patch_credential(monkeypatch)

    def no_gh(*, token, run_context):
        raise VerifierUnavailable("the gh CLI is not on PATH, so no attestation can be verified")

    monkeypatch.setattr(module, "GhCliVerifier", no_gh)
    collector = _build(config_file)
    with pytest.raises(SbomAttestationError, match="gh CLI"):
        collector.run(collector.ctx)
    assert _codes(collector, "error") == ["VERIFIER_UNAVAILABLE"]


def test_a_run_with_no_scratch_aborts_with_verifier_unavailable_and_makes_no_temporary_directory(
    config_file, monkeypatch, tmp_path
):
    """The real gh verifier on a context with no run behind it: no scratch, so no gh, and no fallback to the system
    temporary directory (tap's req-tap-plugin-datadir-scratch)."""
    import tempfile

    from tap_plugin.github_core.collectors.sbom_attestation_collector.verifier import GhCliVerifier

    _patch_credential(monkeypatch)
    monkeypatch.setattr(module, "GhCliVerifier", lambda **kw: GhCliVerifier(executable="/bin/true", **kw))
    system_tmp = tmp_path / "system-tmp"
    system_tmp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(system_tmp))
    collector = _build(config_file)
    with pytest.raises(SbomAttestationError, match="no scratch"):
        collector.run(collector.ctx)
    assert _codes(collector, "error") == ["VERIFIER_UNAVAILABLE"] and collector.submitted == []
    assert list(system_tmp.iterdir()) == []


def _patch_sigstore_core_path(monkeypatch):
    """Replace what `run` builds on the default path; record what each piece was given."""
    built: dict[str, Any] = {}
    _patch_credential(monkeypatch)

    class Fetcher:
        def __init__(self, client):
            built["fetcher_client"] = client

    class Verifier(RecordedVerifier):
        def __init__(self, fetcher, *, run_context):
            super().__init__({DIGEST: recorded_results()})
            built["verifier_fetcher"] = fetcher
            built["verifier_run_context"] = run_context

    def no_gh(**kw):
        raise AssertionError("the default path must not build the gh verifier")

    monkeypatch.setattr(module, "GithubAttestationFetcher", Fetcher)
    monkeypatch.setattr(module, "SigstoreCoreVerifier", Verifier)
    monkeypatch.setattr(module, "GhCliVerifier", no_gh)
    return built


def test_the_default_verifier_is_sigstore_core_built_from_the_collector_credential(config_file_default_verifier, monkeypatch):
    built = _patch_sigstore_core_path(monkeypatch)
    collector = _build(config_file_default_verifier)
    collector.run(collector.ctx)
    assert len(collector.submitted) == 1
    assert built["verifier_fetcher"] is not None and built["fetcher_client"] is not None
    # sigstore-core 0.7.0 takes the calling run's context and keeps its TUF cache in that run's scratch.
    assert built["verifier_run_context"] is collector.ctx
    assert _Built.clients[0]["token"] == "stand-in-value-one"  # the one client the fetcher and the lister share
    assert "stand-in-value-one" not in json.dumps(_all_diagnostics(collector))


def test_sigstore_core_not_installed_aborts_with_verifier_unavailable_as_the_reason(config_file_default_verifier, monkeypatch):
    _patch_sigstore_core_path(monkeypatch)

    def missing(fetcher, **kw):
        raise VerifierUnavailable("sigstore_core with DSSE verification is not installed")

    monkeypatch.setattr(module, "SigstoreCoreVerifier", missing)
    collector = _build(config_file_default_verifier)
    with pytest.raises(SbomAttestationError, match="not installed"):
        collector.run(collector.ctx)
    assert _codes(collector, "error") == ["VERIFIER_UNAVAILABLE"] and collector.submitted == []


class TestSelfTest:
    def _run(self, config_file, monkeypatch, gh="/usr/bin/gh", verifier=None):
        class Collector(SbomAttestationCollector):
            pass

        Collector.verifier = verifier
        monkeypatch.setattr(module, "resolve_github_secret", lambda ref: SimpleNamespace(kind="github", data={}))
        import shutil

        monkeypatch.setattr(shutil, "which", lambda name: gh)
        return Collector.self_test(github_config(config_file))

    def test_ready_when_config_trust_list_credential_and_gh_are_present(self, config_file, monkeypatch):
        result = self._run(config_file, monkeypatch)
        assert result.status.value == "ready"

    def test_a_missing_gh_is_misconfigured_unless_a_verifier_is_injected(self, config_file, monkeypatch):
        assert self._run(config_file, monkeypatch, gh=None).status.value == "misconfigured"
        assert self._run(config_file, monkeypatch, gh=None, verifier=RecordedVerifier({})).status.value == "ready"

    def test_the_default_verifier_needs_sigstore_core_not_gh(self, config_file_default_verifier, monkeypatch):
        monkeypatch.setattr(module, "load_sigstore_core", lambda: None)
        result = self._run(config_file_default_verifier, monkeypatch, gh=None)  # no gh on PATH, and none needed
        assert result.status.value == "ready"

    def test_a_missing_sigstore_core_is_misconfigured_on_the_default_path(self, config_file_default_verifier, monkeypatch):
        def missing():
            raise VerifierUnavailable("sigstore_core with DSSE verification is not installed")

        monkeypatch.setattr(module, "load_sigstore_core", missing)
        assert self._run(config_file_default_verifier, monkeypatch).status.value == "misconfigured"

    def test_unusable_settings_are_unconfigured(self, monkeypatch):
        assert self._run({}, monkeypatch).status.value == "unconfigured"

    def test_a_configuration_naming_no_envelope_is_unconfigured(self, config_file, monkeypatch):
        class Collector(SbomAttestationCollector):
            pass

        Collector.verifier = RecordedVerifier({})
        result = Collector.self_test(github_config(config_file, secret_ref=""))
        assert result.status.value == "unconfigured"
        assert any("names no envelope" in c.message for c in result.checks)
