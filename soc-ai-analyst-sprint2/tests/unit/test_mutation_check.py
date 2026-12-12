"""Keep mutation evidence honest when pytest or the worker fails."""

import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import mutation_check as campaign
from scripts.mutation_pytest import MARKER, Outcomes


def evidence(**changes):
    result = dict(exit_code=0, failures=0, errors=0, collected=3, subtests=0)
    result.update(changes)
    return MARKER + json.dumps(result)


@pytest.mark.parametrize(
    ("worker", "outcome", "output", "expected"),
    [
        ("normal", "killed", evidence(exit_code=1, failures=1), "killed"),
        ("normal", "survived", evidence(), "survived"),
        ("normal", "killed", "timeout", "timeout"),
        ("exception", "killed", evidence(exit_code=1, failures=1), "worker_error"),
        ("normal", "killed", evidence(exit_code=2, errors=1), "test_error"),
        ("normal", "killed", evidence(exit_code=1, errors=1), "test_error"),
        ("normal", "killed", evidence(exit_code=5, collected=0), "runner_error"),
        ("normal", "killed", evidence(exit_code=1), "runner_error"),
        ("normal", "survived", evidence(failures=1), "runner_error"),
        ("normal", "killed", "pytest failed without evidence", "runner_error"),
        ("normal", "killed", evidence() + "\n" + evidence(), "runner_error"),
        ("normal", "killed", MARKER + "[]", "runner_error"),
        ("normal", "killed", evidence(failures=True), "runner_error"),
    ],
)
def test_verdict_requires_a_real_test_failure(worker, outcome, output, expected):
    assert campaign.verdict(worker, outcome, output) == expected


def report(statuses):
    return {
        **dict.fromkeys(
            ("profile", "cosmic_ray", "sources", "runtime", "harness", "environment"),
            "unchanged",
        ),
        "per_module": 1,
        "timeout_seconds": 20,
        "baseline": json.loads(evidence()[len(MARKER) :]),
        "mutants": [{"id": key, "status": status} for key, status in statuses.items()],
        "counts": {
            status: list(statuses.values()).count(status)
            for status in statuses.values()
        },
    }


def test_equal_scores_do_not_hide_lost_detection():
    before = report({"a": "killed", "b": "survived"})
    after = report({"a": "survived", "b": "killed"})
    result = campaign.compare(before, after)
    assert not result["preserved"]
    assert result["lost_detection"] == ["a"]


def test_fewer_collected_tests_can_preserve_each_detected_mutant():
    before = report({"a": "killed", "b": "survived"})
    after = deepcopy(before)
    after["baseline"].update(collected=1, subtests=3)
    assert campaign.compare(before, after)["preserved"]


@pytest.mark.parametrize(
    "change",
    ["sources", "harness", "identities", "errors", "counts", "selection", "test_args"],
)
def test_incomparable_or_unresolved_campaigns_are_rejected(change):
    before = report({"a": "killed", "b": "survived"})
    after = deepcopy(before)
    if change in ("sources", "harness", "selection", "test_args"):
        after[change] = "changed"
    elif change == "identities":
        after["mutants"][0]["id"] = "different"
    elif change == "errors":
        after["baseline"]["errors"] = 1
    else:
        after["counts"] = {"killed": 2}
    with pytest.raises(ValueError):
        campaign.compare(before, after)


@pytest.mark.parametrize("status", ["timeout", "test_error", "worker_error", "pending"])
def test_non_verdicts_cannot_be_included_in_detection_totals(status):
    pending = report({"a": status})
    with pytest.raises(ValueError, match="Unresolved"):
        campaign.compare(pending, pending)


def test_sample_is_independent_of_cosmic_job_order_and_random_ids():
    def item(module, occurrence, job_id):
        return SimpleNamespace(
            job_id=job_id,
            mutations=[
                SimpleNamespace(
                    module_path=Path(module),
                    operator_name="example",
                    occurrence=occurrence,
                    start_pos=(2, 1),
                    end_pos=(2, 2),
                    operator_args={},
                )
            ],
        )

    original = [
        item(module, number, str(number))
        for module in campaign.MODULES
        for number in range(5)
    ]
    reordered = [
        item(module, number, "new-id")
        for module in reversed(campaign.MODULES)
        for number in reversed(range(5))
    ]
    first = [record for record, _ in campaign.select(original, 2)]
    assert first == [record for record, _ in campaign.select(reordered, 2)]
    assert len(first) == 4


def test_failed_subtests_are_counted_as_test_failures():
    outcomes = Outcomes()
    outcomes.pytest_runtest_logreport(
        SimpleNamespace(context={}, failed=True, when="call")
    )
    outcomes.pytest_runtest_logreport(SimpleNamespace(failed=True, when="setup"))
    assert (outcomes.subtests, outcomes.failures, outcomes.errors) == (1, 1, 1)


@pytest.mark.parametrize("directory", campaign.COPY_DIRECTORIES)
def test_output_cannot_recurse_into_its_own_source_copy(
    tmp_path, monkeypatch, directory
):
    monkeypatch.setattr(campaign, "ROOT", tmp_path)
    with pytest.raises(ValueError, match="outside the source trees"):
        campaign.output_path(tmp_path / directory / "mutation-output")


def test_ignored_output_directory_is_outside_the_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(campaign, "ROOT", tmp_path)
    output = tmp_path / ".mutation-runs" / "example"
    assert campaign.output_path(output) == output.resolve()


def test_bounded_profile_cannot_silently_mutate_unselected_functions(tmp_path):
    source = tmp_path / "critical.py"
    source.write_text(
        "def unrelated():\n    return False\n\ndef guard():\n    return True\n",
        encoding="utf-8",
    )
    profile = {"functions": {"critical.py": ("guard",)}}
    ranges = campaign.function_ranges(profile, tmp_path)

    def item(line):
        return SimpleNamespace(
            mutations=[
                SimpleNamespace(
                    module_path=Path("critical.py"),
                    operator_name="example",
                    occurrence=line,
                    start_pos=(line, 0),
                    end_pos=(line, 1),
                    operator_args={},
                )
            ]
        )

    selected = campaign.select(
        [item(2), item(5)],
        10,
        modules=("critical.py",),
        ranges=ranges,
    )
    assert [record["start"][0] for record, _ in selected] == [5]
    with pytest.raises(ValueError, match="No generated mutations"):
        campaign.select([item(2)], 10, modules=("critical.py",), ranges=ranges)


def test_renamed_or_missing_target_function_stops_the_campaign(tmp_path):
    (tmp_path / "critical.py").write_text("def replacement():\n    pass\n")
    with pytest.raises(ValueError, match="Missing profile functions"):
        campaign.function_ranges(
            {"functions": {"critical.py": ("original_guard",)}},
            tmp_path,
        )


def test_syntax_exclusion_requires_proof_and_cannot_hide_a_valid_mutant(tmp_path):
    (tmp_path / "critical.py").write_text(
        "def guard(confidence):\n    return {**confidence}\n",
        encoding="utf-8",
    )
    item = SimpleNamespace(
        mutations=[
            SimpleNamespace(
                module_path=Path("critical.py"),
                operator_name="core/ReplaceBinaryOperator_Pow_RShift",
                occurrence=0,
                start_pos=(2, 12),
                end_pos=(2, 14),
                operator_args={},
            )
        ]
    )
    identity = campaign.mutation_record(item)["id"]
    policy = {"expected": "**", "replacement": ">>", "reason": "invalid unpack"}
    profile = {"excluded_mutants": {identity: policy}}
    [excluded] = campaign.validated_exclusions(profile, tmp_path, [item])
    assert excluded["id"] == identity and excluded["status"] == "invalid_syntax"
    policy["replacement"] = "**"
    with pytest.raises(ValueError, match="syntactically valid"):
        campaign.validated_exclusions(profile, tmp_path, [item])
