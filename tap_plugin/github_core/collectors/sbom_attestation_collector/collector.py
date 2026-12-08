"""SbomAttestationCollector: CI-signed CycloneDX SBOMs, verified against the trust list, mapped to findings.

Spec: specs/spec-github-core-v0.md (req-github-core-sbom-attestations). One run reads every subject its run
configuration names (req-github-core-run-configuration), verifies its attestations (``verifier.py``), keeps the highest revision per serial as
current and the earlier ones as superseded, maps them through computing_core's verified parser and this
plugin's ``sbom_vulnerability_grift``, and submits the result through ``CollectorBase.submit_grift`` with the
default abort on rejection.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from tap_cares.collectors import (
    CollectorConfig,
    CollectorDocRef,
    CollectorReadinessStatus,
    CollectorSelfTestResult,
    check_fail,
    check_pass,
)
from tap_cares.collectors.base import CollectorBase
from tap_cares.exceptions import SecretError
from tap_cares.run_report import Scope

from ..github_collector.api_client import GithubClient
from ..github_collector.auth import GithubAuth
from ..github_collector.batch import with_header
from ..github_collector.secret import SCHEMA_BY_KIND, api_base_url, configured_secret_ref, resolve_github_secret
from .config import (
    SCHEMA_VERSION,
    SbomAttestationConfig,
    TrustedSigner,
    load_trusted_signers,
    parse_config,
    settings_schema,
)
from .errors import SbomAttestationError
from .lister import AttestationLister, GithubAttestationLister
from .pipeline import PipelineResult, run_pipeline
from .verifier import (
    AttestationVerifier,
    GhCliVerifier,
    GithubAttestationFetcher,
    SigstoreCoreVerifier,
    load_sigstore_core,
)

if TYPE_CHECKING:
    from tap_cares.run_context import CollectionContext

#: The one unit of work a run declares (req-tap-cares-run-conclusion): the attestations of the configured subjects.
ATTESTATIONS_SCOPE = Scope("surface", "sbom-attestations")

# Log site tokens for the recorder. Minted via scripts/log-site-id.
_SITE_RUN_STARTED = "e6af"
_SITE_ABORT_CONFIG = "e328"
_SITE_ABORT_CREDENTIAL = "f748"
_SITE_ABORT_VERIFY = "e756"
_SITE_SUBJECT = "7d4e"
_SITE_UNVERIFIED = "2680"
_SITE_UNLISTED = "a575"
_SITE_UNSCANNED = "0511"
_SITE_NOTHING_TO_SUBMIT = "d962"
_SITE_SUBMITTED = "6349"

_DOCS = (
    CollectorDocRef(
        plugin="github_core",
        doc="collector",
        section="sbom-attestations",
        label="GitHub Core SBOM attestation collector",
    ),
)


class SbomAttestationCollector(CollectorBase):
    """Fetch, verify and feed signed SBOM attestations to the SBOM vulnerability mapping."""

    #: The run configuration (req-github-core-run-configuration, req-tap-cares-runconfig-schema-1): the
    #: subjects, the trust list and the verifier, read from `ctx.config.settings`. The plugin seeds
    #: none — the subjects are a deployment's own images — so an operator creates one before the
    #: collector can run.
    CONFIG_SCHEMA: ClassVar[dict[str, Any]] = settings_schema()
    CONFIG_SCHEMA_VERSION: ClassVar[int] = SCHEMA_VERSION
    #: The envelope kinds a configuration's `secret_ref` may name: the GitHub Core collector's.
    SECRET_KINDS: ClassVar[dict[str, Any]] = dict(SCHEMA_BY_KIND)
    #: One run at a time: two overlapping runs would land the same revisions twice, and two
    #: configurations may name the same subjects.
    OVERLAP_WITHIN_CONFIGURATION: ClassVar[bool] = False
    OVERLAP_ACROSS_CONFIGURATIONS: ClassVar[bool] = False

    #: Tests replace these to run offline (req-github-core-sbom-attestations-8). Production builds the
    #: `gh`-backed verifier and the REST lister from the collector credential.
    verifier: ClassVar[AttestationVerifier | None] = None
    lister: ClassVar[AttestationLister | None] = None

    @classmethod
    def self_test(cls, config: CollectorConfig) -> CollectorSelfTestResult:
        """Settings valid, trust list valid, credential placed, and `gh` present when no verifier is injected."""
        checks: list[Any] = []

        def stop(summary: str) -> CollectorSelfTestResult:
            return CollectorSelfTestResult.from_checks(checks, summary=summary, docs=_DOCS)

        try:
            settings = parse_config(config.settings)
            signers = load_trusted_signers(settings.trusted_signers_path)
        except SbomAttestationError as exc:
            checks.append(
                check_fail("SBOM_CONFIG_VALID", str(exc), readiness_status=CollectorReadinessStatus.UNCONFIGURED, docs=_DOCS)
            )
            return stop("The SBOM attestation settings or trust list are unusable.")
        checks.append(
            check_pass(
                "SBOM_CONFIG_VALID",
                f"{len(settings.subjects)} subject(s); {len(signers)} trusted signer(s).",
                context={"subjects": len(settings.subjects), "signers": len(signers)},
                docs=_DOCS,
            )
        )
        try:
            resolve_github_secret(configured_secret_ref(config.secret_ref))
        except SecretError as exc:
            checks.append(
                check_fail("GITHUB_SECRET_VALID", f"Collector credential is unusable: {exc}", readiness_status=CollectorReadinessStatus.UNCONFIGURED, docs=_DOCS)
            )
            return stop("No usable collector credential.")
        checks.append(check_pass("GITHUB_SECRET_VALID", "Collector credential resolves.", docs=_DOCS))
        if cls.verifier is None and settings.verifier == "gh":
            import shutil

            if shutil.which("gh") is None:
                checks.append(
                    check_fail(
                        "GH_CLI_PRESENT",
                        "The gh CLI is not on PATH; attestations cannot be verified.",
                        readiness_status=CollectorReadinessStatus.MISCONFIGURED,
                        docs=_DOCS,
                    )
                )
                return stop("The gh CLI that verifies attestations is missing.")
            checks.append(check_pass("GH_CLI_PRESENT", "The gh CLI is on PATH.", docs=_DOCS))
        elif cls.verifier is None:
            try:
                load_sigstore_core()
            except SbomAttestationError as exc:
                checks.append(
                    check_fail("SIGSTORE_CORE_PRESENT", str(exc), readiness_status=CollectorReadinessStatus.MISCONFIGURED, docs=_DOCS)
                )
                return stop("The sigstore_core verifier is unavailable.")
            checks.append(check_pass("SIGSTORE_CORE_PRESENT", "sigstore_core DSSE verification is installed.", docs=_DOCS))
        return stop("SBOM attestation collector is ready.")

    def _submit(self, document: dict[str, Any], **kwargs: Any) -> Any:
        """Stamp core's format "1" header on the finished document, then import it through the run context.

        `sbom_vulnerability_grift` is Django-free and leaves the header empty; the header reads the grid.
        """
        return self._ctx.submit_grift(with_header(document), **kwargs)

    def _abort(self, site: str, code: str, message: str) -> None:
        self._ctx.report.error(site, code, message)
        raise SbomAttestationError(message)

    def run(self, ctx: CollectionContext) -> None:
        #: Core's run context (req-tap-cares-run-report), bound for the run as the github collector binds it.
        self._ctx = ctx
        ctx.report.declare_scopes([ATTESTATIONS_SCOPE])
        self._ctx.report.info(_SITE_RUN_STARTED, "RUN_STARTED", "SBOM attestation collection started.")
        try:
            config: SbomAttestationConfig = parse_config(ctx.config.settings)
            signers: tuple[TrustedSigner, ...] = load_trusted_signers(config.trusted_signers_path)
        except SbomAttestationError as exc:
            self._abort(_SITE_ABORT_CONFIG, "CONFIG_UNUSABLE", f"Run configuration settings or trust list unusable: {exc}")
            return
        verifier = type(self).verifier
        lister = type(self).lister
        if verifier is None or lister is None:
            try:
                secret = resolve_github_secret(configured_secret_ref(ctx.config.secret_ref))
                data = dict(secret.data)
                auth = GithubAuth(kind=secret.kind, data=data, api_base_url=api_base_url(data), owner=config.owner)
                token = auth.token()
            except Exception as exc:  # noqa: BLE001 - any credential failure stops the run, loudly
                self._abort(_SITE_ABORT_CREDENTIAL, "SECRET_UNUSABLE", f"GitHub credential unusable: {type(exc).__name__}: {exc}")
                return
            client = GithubClient(token=token, api_base_url=api_base_url(data))
            if verifier is None:
                try:
                    # Both verifiers keep what they write in the run's own scratch (`ctx.scratch_env()`): gh's home,
                    # or sigstore_core's TUF cache. Core removes it when the run ends, so there is nothing to close.
                    if config.verifier == "gh":
                        verifier = GhCliVerifier(token=token, run_context=ctx)
                    else:
                        verifier = SigstoreCoreVerifier(GithubAttestationFetcher(client), run_context=ctx)
                except SbomAttestationError as exc:
                    self._abort(_SITE_ABORT_VERIFY, "VERIFIER_UNAVAILABLE", str(exc))
                    return
            if lister is None:
                lister = GithubAttestationLister(client)
        try:
            result = run_pipeline(config, signers, verifier, lister)
        except SbomAttestationError as exc:
            self._abort(_SITE_ABORT_VERIFY, "ATTESTATION_REFUSED", f"Nothing was submitted: {exc}")
            return
        self._report(result)

        if result.grift is None:
            self._ctx.report.warn(
                _SITE_NOTHING_TO_SUBMIT,
                "NOTHING_TO_SUBMIT",
                "No subject has a scanned current revision, so there are no findings to state or resolve.",
            )
            ctx.report.set_summary(
                f"Verified {len(result.subjects)} subject(s); none carried vulnerabilities[]; nothing submitted."
            )
            ctx.report.scope_done(ATTESTATIONS_SCOPE, "complete")
            return
        self._submit(result.grift.document)
        counts = result.grift
        self._ctx.report.info(
            _SITE_SUBMITTED,
            "SBOM_BATCH_SUBMITTED",
            f"Submitted {counts.findings_open} open and {counts.findings_resolved} resolved finding(s), "
            f"{counts.vulnerabilities} vulnerabilit(ies), {counts.scanners} scanner(s).",
            message_data={"components": len(counts.components), "notes": list(counts.notes)},
        )
        ctx.report.set_summary(
            f"{len(result.subjects)} subject(s): {counts.findings_open} open, {counts.findings_resolved} resolved "
            f"finding(s), {counts.vulnerabilities} vulnerabilit(ies)."
        )
        ctx.report.scope_done(ATTESTATIONS_SCOPE, "complete")

    def _report(self, result: PipelineResult) -> None:
        for s in result.subjects:
            self._ctx.report.info(
                _SITE_SUBJECT,
                "SUBJECT_VERIFIED",
                f"{s.image}@{s.digest[:19]}: revision {s.current_version} ({s.status}) signed by {s.current_signer}; "
                f"{len(s.superseded_versions)} earlier revision(s), {s.superseded_unscanned} without vulnerabilities[].",
                message_data={
                    "image": s.image,
                    "digest": s.digest,
                    "status": s.status,
                    "current_version": s.current_version,
                    "superseded_versions": list(s.superseded_versions),
                    "verified": s.verified,
                    "listed": s.listed,
                },
            )
            if s.unverified:
                self._ctx.report.warn(
                    _SITE_UNVERIFIED,
                    "ATTESTATIONS_NOT_ON_TRUST_LIST",
                    f"{s.image}@{s.digest[:19]}: GitHub lists {s.listed} CycloneDX attestation(s) but {s.verified} verified "
                    f"against the trust list. The other {s.unverified} were not read.",
                    message_data={"image": s.image, "digest": s.digest, "listed": s.listed, "verified": s.verified},
                )
            if s.listed is None:
                self._ctx.report.warn(
                    _SITE_UNLISTED,
                    "ATTESTATION_LISTING_UNOBSERVED",
                    f"{s.image}@{s.digest[:19]}: GitHub's attestation listing could not be read, so attestations "
                    f"outside the trust list are unobserved (not zero).",
                    message_data={"image": s.image, "digest": s.digest, "notes": list(s.notes)},
                )
            if s.status == "unscanned":
                self._ctx.report.warn(
                    _SITE_UNSCANNED,
                    "CURRENT_REVISION_UNSCANNED",
                    f"{s.image}@{s.digest[:19]}: the newest verified revision ({s.current_version}) was never scanned; "
                    f"it states and resolves nothing.",
                    message_data={"image": s.image, "digest": s.digest, "current_version": s.current_version},
                )
