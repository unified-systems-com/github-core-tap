"""Run contexts for tests that drive the collectors' helpers directly (req-tap-cares-run-report).

The collectors report only through the run context core hands `run(self, ctx)` and bind it to
`self._ctx` for the run. A test that builds a collector with `__new__` and calls a helper binds one
itself: a real `CollectionContext` when it reads the report back, or a `SpyContext` when it only wants
each call captured.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tap_cares.collectors.config import CollectorConfig
from tap_cares.run_context import CollectionContext
from tap_cares.tests.fakes import fake_config


def report_context(collector_class: type | None = None, config: CollectorConfig | None = None) -> CollectionContext:
    """A real run context, as core builds one; read it back with `ctx.report.entries(level)`.

    `config` is the run configuration the context carries (`ctx.config`); a test that drives `run`
    passes one built with `run_config_support.github_config`, since both collectors read their
    settings from it. A helper-only test can leave it out.
    """
    if collector_class is None:
        from tap_plugin.github_core.collectors.github_collector.collector import GithubCollector

        collector_class = GithubCollector
    return CollectionContext(
        config or fake_config(), collector_class=collector_class, registry_key="github_core:github_core"
    )


def _ignore(*args: Any, **kwargs: Any) -> None:
    return None


class _SpyReport:
    """Hands each diagnostic to the test's own callable for its level; ignores the rest."""

    def __init__(self) -> None:
        self.on_info: Callable[..., Any] = _ignore
        self.on_warn: Callable[..., Any] = _ignore
        self.on_error: Callable[..., Any] = _ignore

    def info(self, *args: Any, **kwargs: Any) -> None:
        self.on_info(*args, **kwargs)

    def warn(self, *args: Any, **kwargs: Any) -> None:
        self.on_warn(*args, **kwargs)

    def error(self, *args: Any, **kwargs: Any) -> None:
        self.on_error(*args, **kwargs)


class SpyContext:
    """A stand-in run context whose report captures diagnostics through `report.on_<level>`."""

    def __init__(self) -> None:
        self.report = _SpyReport()
