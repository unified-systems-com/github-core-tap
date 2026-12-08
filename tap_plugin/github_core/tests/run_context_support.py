"""Run contexts for tests that drive the collectors' helpers directly (req-tap-cares-run-report).

The collectors report only through the run context core hands `run(self, ctx)` and bind it to
`self._ctx` for the run. A test that builds a collector with `__new__` and calls a helper binds one
itself: a real `CollectionContext` when it reads the report back, or a `SpyContext` when it only wants
each call captured.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from tap_cares.collectors.config import CollectorConfig
from tap_cares.run_context import CollectionContext, RunContext
from tap_cares.tests.fakes import fake_config
from tap_plugins.datadir import scratch_env as core_scratch_env


def report_context(collector_class: type | None = None, config: CollectorConfig | None = None) -> CollectionContext:
    """A real run context, as core builds one; read it back with `ctx.report.entries(level)`.

    `config` is the run configuration the context carries (`ctx.config`); a test that drives `run`
    passes one built with `run_config_support.github_config`, since both collectors read their
    settings from it. A helper-only test can leave it out.
    """
    if collector_class is None:
        from tap_plugin.github_core.collectors.github_collector.collector import GithubCollector

        collector_class = GithubCollector
    # run=None: a bare context with no job row behind it (tap#1737), so it counts nothing and has no scratch.
    return CollectionContext(
        config or fake_config(), collector_class=collector_class, registry_key="github_core:github_core", run=None
    )


class ScratchRun(RunContext):
    """A run context whose scratch is `run_dir`, laid out by core's own `scratch_env` (req-tap-plugin-datadir-scratch-env).

    Inside a real run `ctx.scratch_env()` returns HOME, TMPDIR and the XDG homes, each an existing directory inside
    the run's scratch, which core removes when the run ends; this one does the same over a test's directory and
    counts how often it is asked.
    """

    def __init__(self, run_dir: Path) -> None:
        super().__init__(owner_slug="github_core")
        self.run_dir = run_dir
        self.scratch_env_calls = 0

    def scratch_env(self) -> dict[str, str]:
        self.scratch_env_calls += 1
        return core_scratch_env(self.run_dir)


def scratch_run(tmp_path: Path) -> ScratchRun:
    """A `ScratchRun` over a fresh private `run` directory under the test's `tmp_path`."""
    run_dir = tmp_path / "run"
    run_dir.mkdir(mode=0o700)
    return ScratchRun(run_dir)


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
