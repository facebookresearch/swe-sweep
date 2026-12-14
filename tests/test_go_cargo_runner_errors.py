"""GoSuite, CargoSuite, and CargoSnapshotSuite must not suppress non-zero exits when seen > 0."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


class _DummyCap:
    def clip(self, text: str) -> tuple[str, bool]:
        return text, False


def _load_class(task: str, module_path: str, class_name: str):
    shared = str(ROOT / "tasks" / task / "tests" / "shared")
    for key in list(sys.modules):
        if key == "swesweep_eval" or key.startswith("swesweep_eval."):
            del sys.modules[key]
    sys.path.insert(0, shared)
    try:
        mod = __import__(module_path, fromlist=[class_name])
        repro_mod = __import__(
            "swesweep_eval.eval.suites.concrete.reproduction_evaluation",
            fromlist=["ReproductionEvaluationSuite"],
        )
        return getattr(mod, class_name), repro_mod.ReproductionEvaluationSuite
    finally:
        sys.path.remove(shared)


def test_go_suite_crash_after_passing_test_emits_error():
    GoSuite, _ = _load_class("swe-sweep__echo", "swesweep_eval.eval.suites.concrete.go", "GoSuite")
    stdout = "\n".join(
        [
            json.dumps({"Action": "pass", "Package": "pkg/a", "Test": "TestA"}),
            "panic: runtime error: invalid memory address",
        ]
    )

    class Env:
        def execute(self, _cmd, **_kwargs):
            return SimpleNamespace(returncode=2, stdout=stdout)

    suite = GoSuite()
    outcomes, timed_out, _cap = suite.run_selected(Env(), "/repo", ["pkg/a"], ["TestA", "TestB"], 30, _DummyCap(), "1")

    assert timed_out is False
    assert outcomes["pkg/a::TestA"] == "passed"
    assert any(v == "error" for v in outcomes.values())


def test_go_suite_multi_package_build_failure_not_discarded_when_sibling_passes():
    GoSuite, _ = _load_class("swe-sweep__echo", "swesweep_eval.eval.suites.concrete.go", "GoSuite")
    responses = [
        SimpleNamespace(
            returncode=0,
            stdout=json.dumps({"Action": "pass", "Package": "pkg/a", "Test": "TestA"}) + "\n",
        ),
        SimpleNamespace(returncode=1, stdout="# pkg/b\n./b_test.go:10: undefined: Foo\n"),
    ]

    class Env:
        def __init__(self):
            self.idx = 0

        def execute(self, _cmd, **_kwargs):
            res = responses[self.idx]
            self.idx += 1
            return res

    suite = GoSuite()
    outcomes, timed_out, _cap = suite.run_selected(Env(), "/repo", ["pkg/a", "pkg/b"], [], 30, _DummyCap(), "1")

    assert timed_out is False
    assert outcomes["pkg/a::TestA"] == "passed"
    assert outcomes["pkg/b::<build>"] == "error"


def test_go_suite_normal_failure_does_not_add_synthetic_runner_error():
    GoSuite, _ = _load_class("swe-sweep__echo", "swesweep_eval.eval.suites.concrete.go", "GoSuite")
    stdout = "\n".join(
        [
            json.dumps({"Action": "pass", "Package": "pkg/a", "Test": "TestA"}),
            json.dumps({"Action": "fail", "Package": "pkg/a", "Test": "TestB"}),
        ]
    )

    class Env:
        def execute(self, _cmd, **_kwargs):
            return SimpleNamespace(returncode=1, stdout=stdout)

    suite = GoSuite()
    outcomes, timed_out, _cap = suite.run_selected(Env(), "/repo", ["pkg/a"], [], 30, _DummyCap(), "1")

    assert timed_out is False
    assert outcomes == {"pkg/a::TestA": "passed", "pkg/a::TestB": "failed"}


def test_go_suite_run_all_returns_none_on_total_build_failure():
    GoSuite, _ = _load_class("swe-sweep__echo", "swesweep_eval.eval.suites.concrete.go", "GoSuite")

    class Env:
        def execute(self, _cmd, **_kwargs):
            return SimpleNamespace(returncode=1, stdout="# pkg/a\ncompile error\n")

    suite = GoSuite()
    outcomes, timed_out, _cap = suite.run_all(Env(), "/repo", 30, _DummyCap(), "1")

    assert timed_out is False
    assert outcomes is None


def test_cargo_suite_crash_after_passing_test_emits_error():
    CargoSuite, ReproEval = _load_class("swe-sweep__tokio", "swesweep_eval.eval.suites.concrete.cargo", "CargoSuite")
    stdout = "test test_ok ... ok\nSIGABRT: process aborted\n"

    class Env:
        def execute(self, _cmd, **_kwargs):
            return SimpleNamespace(returncode=101, stdout=stdout)

    suite = ReproEval(CargoSuite())
    outcomes, timed_out, _cap = suite.run_selected(Env(), "/repo", [(".", "my_int")], ["test_ok"], 30, _DummyCap(), "1")

    assert timed_out is False
    assert outcomes["my_int::test_ok"] == "passed"
    assert any(v == "error" for v in outcomes.values())


def test_cargo_suite_multi_target_compile_error_preserved_after_passing_target():
    CargoSuite, ReproEval = _load_class("swe-sweep__tokio", "swesweep_eval.eval.suites.concrete.cargo", "CargoSuite")
    responses = [
        SimpleNamespace(returncode=0, stdout="test test_ok ... ok\n"),
        SimpleNamespace(returncode=101, stdout="error[E0425]: cannot find value `x`\n"),
    ]

    class Env:
        def __init__(self):
            self.idx = 0

        def execute(self, _cmd, **_kwargs):
            res = responses[self.idx]
            self.idx += 1
            return res

    suite = ReproEval(CargoSuite())
    outcomes, timed_out, _cap = suite.run_selected(
        Env(), "/repo", [(".", "tgt_ok"), (".", "tgt_bad")], [], 30, _DummyCap(), "1"
    )

    assert timed_out is False
    assert outcomes["tgt_ok::test_ok"] == "passed"
    assert outcomes["tgt_bad::<build>"] == "error"


def test_cargo_suite_workspace_crash_after_passing_test_emits_error():
    CargoSuite, ReproEval = _load_class("swe-sweep__tokio", "swesweep_eval.eval.suites.concrete.cargo", "CargoSuite")

    class Env:
        def execute(self, _cmd, **_kwargs):
            return SimpleNamespace(returncode=101, stdout="test a::t1 ... ok\nerror: could not compile `b`\n")

    suite = ReproEval(CargoSuite())
    outcomes, timed_out, _cap = suite.run_all(Env(), "/repo", 30, _DummyCap(), "1")

    assert timed_out is False
    assert outcomes["a::t1"] == "passed"
    assert any(v == "error" for v in outcomes.values())


def test_cargo_snapshot_suite_crash_after_passing_test_emits_error():
    CargoSnapshotSuite, ReproEval = _load_class(
        "swe-sweep__ruff", "swesweep_eval.eval.suites.concrete.cargo_snapshot", "CargoSnapshotSuite"
    )

    class Env:
        def execute(self, _cmd, **_kwargs):
            return SimpleNamespace(returncode=101, stdout="test rules::foo::case1 ... ok\nfatal runtime error: abort\n")

    suite = ReproEval(CargoSnapshotSuite())
    outcomes, timed_out, _cap = suite.run_selected(
        Env(), "/repo", [("crates/ruff_linter", "rules::foo::", None)], ["rules::foo::"], 30, _DummyCap(), "1"
    )

    assert timed_out is False
    assert outcomes["rules::foo::case1"] == "passed"
    assert any(v == "error" for v in outcomes.values())
