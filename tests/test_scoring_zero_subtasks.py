"""Graded trials with n_subtasks <= 0 must not silently erase tasks from the denominator."""

from __future__ import annotations

import pytest

from swesweep.scoring import score_paths
from test_scoring import write_trial


def test_single_trial_zero_subtasks_without_grader_failure_is_rejected(tmp_path):
    write_trial(
        tmp_path,
        "broken-build",
        "swe-sweep__compiled",
        {"n_subtasks": 0, "n_resolved": 0, "visible_ok": 0, "reward": 0.0, "grader_failed": 0.0},
    )
    write_trial(
        tmp_path,
        "other-task",
        "swe-sweep__other",
        {"n_subtasks": 10, "n_resolved": 5, "visible_ok": 1, "reward": 0.5, "grader_failed": 0.0},
    )

    with pytest.raises(ValueError, match="n_subtasks"):
        score_paths([tmp_path])


def test_multi_trial_zero_subtasks_cannot_inflate_score_above_one(tmp_path):
    write_trial(
        tmp_path,
        "trial-0-build-fail",
        "swe-sweep__compiled",
        {"n_subtasks": 0, "n_resolved": 0, "visible_ok": 0, "reward": 0.0, "grader_failed": 0.0},
    )
    write_trial(
        tmp_path,
        "trial-1-solved",
        "swe-sweep__compiled",
        {"n_subtasks": 10, "n_resolved": 10, "visible_ok": 1, "reward": 1.0, "grader_failed": 0.0},
    )

    with pytest.raises(ValueError, match="n_subtasks"):
        score_paths([tmp_path])


def test_zero_subtasks_is_still_allowed_when_grader_failed(tmp_path):
    write_trial(
        tmp_path,
        "infra-fail",
        "swe-sweep__crashed",
        {"n_subtasks": 0, "n_resolved": 0, "visible_ok": 0, "reward": 0.0, "grader_failed": 1.0},
    )
    write_trial(
        tmp_path,
        "ok-task",
        "swe-sweep__ok",
        {"n_subtasks": 4, "n_resolved": 2, "visible_ok": 1, "reward": 0.5, "grader_failed": 0.0},
    )

    report = score_paths([tmp_path])
    assert report["summary"]["evaluation_failures"] == ["swe-sweep__crashed"]
    assert report["summary"]["graded_bugs"] == 4
    assert report["summary"]["score"] == 0.5
