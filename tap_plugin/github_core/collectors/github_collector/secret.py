"""The github_core collector credential: one envelope, an App and/or a token.

`github_core` owns both data shapes and validates them consumer-side via tap_cares
`require_secret_kind`. The bare kind names follow the `aws_static_access_key` precedent — a kind
name describes the credential type, not the owning plugin.

**One envelope, both credentials, chosen per source.** Neither credential dominates, and that is
measured rather than assumed: only an App sees the account's installed-App inventory and its
fine-grained PAT grants; only an owner-minted PAT sees a ruleset's bypass actors. So the envelope
carries an `app` block, a `pat` block, or both, and each collection source asks for the credential
that yields the fuller answer. Where the better one is absent the collector records WHICH
credential would have shown more, which is what turns "we could not see it" into something an
operator can act on.

The older single-credential kinds (`github_pat`, `github_app`) still validate and are folded into
this shape on read — samsite's shipped record declares `github_pat`, and breaking its boot to tidy
a kind name would be a poor trade.

Spec: plugins/github_core/specs/spec-github-core-v0.md
(req-github-core-secret, req-github-core-app-auth).
"""

from __future__ import annotations

from typing import Any

from tap_cares.exceptions import SecretValidationError
from tap_cares.secrets import SecretRef, require_secret_kind, resolve_secret
from tap_cares.secrets.models import Secret

# The kinds and the fold live in a stdlib-only sibling so the host-side skill scripts can
# path-load the SAME fold from a bare checkout (github-core#25). Re-exported here because this
# module is where every in-Django consumer already looks for them.
from .credential_shape import (  # noqa: F401 — re-exports
    GITHUB_KIND,
    LEGACY_APP_KIND,
    LEGACY_PAT_KIND,
    normalize_credentials,
)

#: The names this module has always exported for the legacy kinds. Aliases of the shape module's
#: constants — assigned from a name, not a literal, which is also what keeps a secret scanner from
#: reading a kind label as a credential.
GITHUB_SECRET_KIND = LEGACY_PAT_KIND
GITHUB_APP_SECRET_KIND = LEGACY_APP_KIND

# No fixed SecretRef: since github_core 0.16 each run configuration names its envelope in its
# `secret_ref` (`scope:key`, scope `github_core`), so one grid can watch two accounts with two
# envelopes (req-tap-cares-runconfig-credential, req-github-core-run-configuration). The operator
# still places the envelope under TAP_SECRETS_ROOT (off-grid); `github_core:collector` is the
# conventional key the create-github-app skill writes, not a default anything falls back to.

# github_core owns this schema for the kind's `data` (req-github-core-secret-2).
# Strict: additionalProperties false.
#
# The envelope holds the credential and what an envelope-only liveness check needs to reach GitHub
# and prove the credential authenticates (`api_base_url`), and nothing else
# (req-tap-cares-runconfig-credential, the destination rule). The collection scope (`owner`,
# `repos`) and `initial_run_limit` moved to the collector's run configuration in github_core 0.16
# (req-github-core-run-configuration). An envelope that still carries one is refused, by name:
# each moved field is declared below as a property no value satisfies, so validation fails AT
# that field's path, and `resolve_github_secret` says where it went. Ignoring it would leave the
# operator believing a scope applies that no run reads.
#
# One derivation for the three schemas below (req-tap-derive-once). These had already
# drifted: two carried the full rule and the combined kind carried a bare `^https://`,
# which still admits `https://u:p@host` and `https://host?x=1`. A security constraint
# spelled out three times is a security constraint that will disagree with itself.
#
# https only, a real host, no userinfo, no query, no fragment. The value is interpolated
# into every request URL and handed to `urlopen`, which honours whatever scheme it is
# given; the REST and GraphQL clients carry a `# nosec B310` citing THIS as what makes
# them safe.
_HTTPS_BASE_URL_PATTERN = r"^https://[^\s/@?#]+(/[^\s?#]*)?$"

#: The fields github_core 0.16 moved from the envelope to the run configuration, and where each
#: went. The single list both the schemas and `resolve_github_secret` read.
MOVED_TO_RUN_CONFIGURATION: dict[str, str] = {
    "owner": "settings.scope.owner",
    "repos": "settings.scope.repos",
    "initial_run_limit": "settings.initial_run_limit",
}


def _moved(field: str) -> dict[str, Any]:
    """A property no value satisfies: an envelope carrying `field` fails validation at its path."""
    return {
        "not": {},
        "description": (
            f"Moved to the github_core collector's run configuration ({MOVED_TO_RUN_CONFIGURATION[field]}) "
            "in github_core 0.16. An envelope carrying it is refused; remove it and set it on the configuration."
        ),
    }


_MOVED_PROPERTIES: dict[str, dict[str, Any]] = {field: _moved(field) for field in MOVED_TO_RUN_CONFIGURATION}

GITHUB_PAT_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "description": (
        "Data block of the github_core collector's github_pat credential: a fine-grained, "
        "READ-ONLY personal access token whose resource owner is the observed account. Least "
        "privilege: Metadata + Contents + Actions read on the scoped repositories; Administration "
        "read only if runner nodes are wanted. Never write scopes. The collection scope is the run "
        "configuration's, not the envelope's."
    ),
    "additionalProperties": False,
    "required": ["token"],
    "properties": {
        "token": {
            "type": "string",
            "minLength": 1,
            "description": "The PAT value. Secret material — never logged, never stored on the grid.",
        },
        "api_base_url": {
            "type": "string",
            "minLength": 1,
            "default": "https://api.github.com",
            # https only, and no userinfo/query/fragment. Both clients build request URLs from
            # this value and hand them to urlopen, which honours whatever scheme it is given: an
            # http:// base would carry the PAT in cleartext to a host named by the envelope, and
            # a file:// base would turn an API call into a local read. Refusing it here, once, at
            # the point the value enters the system, beats a check at each consumer.
            "pattern": _HTTPS_BASE_URL_PATTERN,
            "description": (
                "GitHub REST API base URL. Rides with the credential because a GitHub Enterprise "
                "Server tenant has its own base URL and its own PAT. Must be https with no "
                "userinfo, query or fragment — it is interpolated into every request URL."
            ),
        },
        **_MOVED_PROPERTIES,
    },
}


# github_core owns this schema for the `github_app` kind's `data` (req-github-core-app-auth).
# The App is created and installed by an operator on their own machine — GitHub has no API for
# creating one — and the private key is the whole credential: it signs a JWT that is exchanged for
# a short-lived installation token. The instance mounts its secrets root read-only and can never
# write this envelope itself.
GITHUB_APP_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "description": (
        "Data block of the github_core collector's github_app credential: the App's numeric id and "
        "PEM private key. The App's granted permissions are declared at installation time on "
        "GitHub, derived from the collection manifest — never widened here. The collection scope, "
        "and the account whose installation a run authenticates as, are the run configuration's."
    ),
    "additionalProperties": False,
    "required": ["app_id", "private_key"],
    "properties": {
        "app_id": {
            "type": ["integer", "string"],
            "description": "The App's numeric id, the JWT's `iss`. GitHub renders it as a string in some views.",
        },
        "app_slug": {
            "type": "string",
            "description": "The App's URL slug. Not used for auth — carried so a run can say which App it ran as.",
        },
        "private_key": {
            "type": "string",
            "minLength": 1,
            "description": "PEM private key. Secret material — never logged, never stored on the grid.",
        },
        "api_base_url": {
            "type": "string",
            "minLength": 1,
            "default": "https://api.github.com",
            # https only, no userinfo/query/fragment — carried over from GITHUB_PAT_SCHEMA when
            # this combined kind replaced it. The REST and GraphQL clients build request URLs
            # from this value and hand them to `urlopen`, which honours whatever scheme it is
            # given, and both carry a `# nosec B310` citing THIS constraint as what makes them
            # safe. An http:// base would carry the token in cleartext to a host the envelope
            # names; a file:// base would turn an API call into a local read. app_jwt.py
            # re-checks independently because it must hold for the App path even if this
            # schema is bypassed.
            "pattern": _HTTPS_BASE_URL_PATTERN,
            "description": (
                "GitHub REST API base URL; a GitHub Enterprise Server tenant has its own. Must be "
                "https with no userinfo, query or fragment — it is interpolated into every request URL."
            ),
        },
        **_MOVED_PROPERTIES,
    },
}

# github_core owns the schema for the current `github` kind: ONE envelope carrying an App, a
# personal access token, or BOTH (req-github-core-secret-3).
#
# Both, because **neither credential dominates** — measured, not assumed. Only a GitHub App can
# read the account's installed-App inventory and its fine-grained PAT grants; only an owner-minted
# PAT can read a ruleset's bypass actors, because GitHub returns that list solely to a caller with
# write access to the ruleset. An either/or envelope therefore condemns every deployment to one
# permanent blind spot, and which one it gets is decided by a field name.
#
# It also keeps the boot layer out of it: `tap_boot` compares an envelope's kind to exactly one
# declared kind (req-boot-required-secrets-5), so a record could never declare "App or PAT". One
# kind with two optional blocks needs no core change, and the shape stays owned here, which is
# where req-github-core-secret-2 already puts it.
GITHUB_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "description": (
        "Data block of the github_core collector credential. Carries a GitHub App, a read-only "
        "personal access token, or both — the collector uses whichever yields the fuller answer "
        "for each source, and records which credential a missing answer would have needed."
    ),
    "additionalProperties": False,
    "anyOf": [{"required": ["app"]}, {"required": ["pat"]}],
    "properties": {
        "api_base_url": {
            "type": "string",
            "pattern": _HTTPS_BASE_URL_PATTERN,
            "default": "https://api.github.com",
            "description": (
                "GitHub REST API base URL; a GitHub Enterprise Server tenant has its own. HTTPS "
                "only, enforced here rather than trusted: the value is interpolated into a URL "
                "that carries the App JWT and the installation token, and `urlopen` honours "
                "whatever scheme it is given."
            ),
        },
        "app": {
            "type": "object",
            "additionalProperties": False,
            "required": ["app_id", "private_key"],
            "description": (
                "The GitHub App. Sees what a token cannot: the installed-App inventory and the "
                "organization's fine-grained PAT grants."
            ),
            "properties": {
                "app_id": {
                    "type": ["integer", "string"],
                    "description": "The App's numeric id, the JWT's `iss`.",
                },
                "app_slug": {
                    "type": "string",
                    "description": "The App's URL slug. Not used for auth — carried so a run can name what it ran as.",
                },
                "private_key": {
                    "type": "string",
                    "minLength": 1,
                    "description": "PEM private key. Secret material — never logged, never stored on the grid.",
                },
            },
        },
        "pat": {
            "type": "object",
            "additionalProperties": False,
            "required": ["token"],
            "description": (
                "A fine-grained, READ-ONLY personal access token whose resource owner is the "
                "observed account. Sees what an App cannot: a ruleset's bypass actors, which "
                "GitHub discloses only to a caller with write access to the ruleset."
            ),
            "properties": {
                "token": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The token value. Secret material — never logged, never stored on the grid.",
                },
            },
        },
        **_MOVED_PROPERTIES,
    },
}

#: The data schema for each credential kind this collector accepts. The legacy kinds are read-only
#: compatibility: they still validate, and `normalize_credentials` folds them into the current
#: shape so nothing above the seam knows which arrived.
SCHEMA_BY_KIND: dict[str, dict[str, Any]] = {
    GITHUB_KIND: GITHUB_SCHEMA,
    GITHUB_SECRET_KIND: GITHUB_PAT_SCHEMA,
    GITHUB_APP_SECRET_KIND: GITHUB_APP_SCHEMA,
}


class GithubCredentialError(Exception):
    """The collector's credential is missing or otherwise unusable."""


#: The only envelope scope a github_core configuration may name: the plugin's own.
_ENVELOPE_SCOPE = "github_core"


def configured_secret_ref(secret_ref: str) -> SecretRef:
    """The envelope a run configuration names, as a `SecretRef`; refused when it names none.

    A github_core configuration always names its envelope (`req-github-core-run-configuration`):
    there is no fixed ref to fall back on, because a fallback would quietly run one configuration
    with another account's credential. Raises `SecretValidationError`, so every caller that
    already handles an unusable credential handles this the same way.
    """
    scope, sep, key = (secret_ref or "").partition(":")
    if not sep or not scope or not key:
        raise SecretValidationError(
            "the github_core run configuration names no envelope: set its secret_ref to the "
            "`github_core:<key>` envelope the run should use (req-github-core-run-configuration)"
        )
    if scope != _ENVELOPE_SCOPE:
        # Core refuses this first (req-tap-cares-runconfig-credential-7: a component names only its
        # own plugin scope, and these collectors declare no SECRET_SCOPES); checked again here so
        # the collector never opens another plugin's envelope whatever path reaches it.
        raise SecretValidationError(
            f"the github_core run configuration names an envelope of scope {scope!r}; it may name only "
            f"`{_ENVELOPE_SCOPE}:<key>` (req-github-core-run-configuration)"
        )
    return SecretRef(scope=scope, key=key)


def resolve_github_secret(ref: SecretRef) -> Secret:
    """Resolve and validate the collector secret, whichever kind was placed.

    Dispatches on the envelope's own `kind` and validates against that kind's schema. An unknown
    kind is refused by name rather than by schema failure: "kind 'github_oauth' is not one this
    collector accepts" is a fixable message, where a wall of schema errors is not. An envelope that
    still carries a field github_core 0.16 moved to the run configuration is refused naming the
    field and where it went, before the schema says the same thing less helpfully.

    Raises `SecretNotFoundError` (missing) or `SecretValidationError` (unsupported kind, a moved
    field, bad `data` shape) from the secrets subsystem.
    """
    secret = resolve_secret(ref)
    schema = SCHEMA_BY_KIND.get(secret.kind)
    if schema is None:
        raise SecretValidationError(
            f"Secret {secret.ref.qualified!r} has kind {secret.kind!r}; github_core accepts "
            f"{' or '.join(sorted(SCHEMA_BY_KIND))}."
        )
    moved = [field for field in MOVED_TO_RUN_CONFIGURATION if field in (secret.data or {})]
    if moved:
        raise SecretValidationError(
            f"Secret {secret.ref.qualified!r} carries {', '.join(repr(f) for f in moved)}, which github_core "
            "0.16 moved to the collector's run configuration ("
            + ", ".join(f"{f} -> {MOVED_TO_RUN_CONFIGURATION[f]}" for f in moved)
            + "). Remove them from the envelope and set them on the configuration; the envelope keeps only the "
            "credential and api_base_url (req-github-core-run-configuration)."
        )
    require_secret_kind(secret, secret.kind, data_schema=schema)
    return secret


def api_base_url(data: dict[str, Any]) -> str:
    """Return the API base URL with the documented default applied."""
    return data.get("api_base_url") or "https://api.github.com"
