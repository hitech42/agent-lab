"""Guards experiments/schedule.yaml, the schedule the daily workflow runs.

Every other runner test uses a frozen copy (see SCHEDULE_PATH in runner_support). A deliberate
change to the live schedule updates the table below in the same PR: a new hash starts a new
report series.
"""

from datetime import date
from pathlib import Path
from typing import Any

import pytest
from runner_support import LIVE_SCHEDULE_PATH, prices

from agent_lab.harness.config import AgentConfig
from agent_lab.runner.publish import ResultsPublisher
from agent_lab.runner.schedule import ExperimentSchedule, ResolvedTrack
from agent_lab.runner.storage import ResultsStore

BASELINE_HASH = "f7dddf5269a8"
PROMPTS = LIVE_SCHEDULE_PATH.parent / "prompts"


def prompt(name: str) -> str:
    return (PROMPTS / name).read_text().strip()


# ISO weekday: (track name, variant hash, exactly what the variant changes in the baseline)
TRACKS: dict[int, tuple[str, str, dict[str, Any]]] = {
    1: (
        "context-summarize",
        "6cd21827006e",
        {
            "context_strategy": "summarize",
            "context_after_turns": 3,
            "context_keep_last": 2,
            "context_summary_max_tokens": 1024,
        },
    ),
    2: ("tool-design", "371efa20a8b7", {"tool_set": "bash_only"}),
    3: (
        "context-truncate",
        "0e51521e6169",
        {"context_strategy": "truncate_tool_outputs", "context_keep_last": 2},
    ),
    4: ("turn-budget", "69fcff5566d5", {"max_turns": 6}),
    5: ("self-verify", "93ee6f37066f", {"system_prompt": prompt("self_verify.md")}),
    6: ("effort-sweep", "386ac61db6bc", {"effort": "medium"}),
    7: ("aa-test", BASELINE_HASH, {}),  # identical to the baseline: the noise floor
}
every_weekday = pytest.mark.parametrize("weekday", sorted(TRACKS))


def live() -> ExperimentSchedule:
    """Loading validates the whole file; any problem raises ScheduleError."""
    return ExperimentSchedule.from_yaml(LIVE_SCHEDULE_PATH, prices())


def track(weekday: int) -> ResolvedTrack:
    return live().track_for(date(2027, 1, 3 + weekday))  # 2027-01-04 is a Monday


def test_the_baseline_hash_is_pinned() -> None:
    assert ExperimentSchedule.config_hash(live().baseline) == BASELINE_HASH


@every_weekday
def test_each_weekday_has_its_track_and_pinned_variant_hash(weekday: int) -> None:
    resolved = track(weekday)
    name, variant_hash, _ = TRACKS[weekday]
    assert (resolved.weekday, resolved.track.name) == (weekday, name)
    assert ExperimentSchedule.config_hash(resolved.variant) == variant_hash


def test_track_names_are_unique() -> None:
    assert len({track(weekday).track.name for weekday in TRACKS}) == 7


@every_weekday
def test_a_variant_changes_only_what_its_track_is_about(weekday: int) -> None:
    resolved = track(weekday)
    assert resolved.baseline == live().baseline  # every track compares against the same baseline
    before, after = (c.model_dump(exclude={"name"}) for c in (resolved.baseline, resolved.variant))
    assert {k: v for k, v in after.items() if v != before[k]} == TRACKS[weekday][2]


@every_weekday
def test_every_config_is_haiku_with_message_caching(weekday: int) -> None:
    for config in (track(weekday).baseline, track(weekday).variant):
        assert (config.model, config.cache_messages) == ("claude-haiku-5-5", True)


@every_weekday
def test_every_track_uses_the_default_trials_and_caps(weekday: int) -> None:
    resolved = track(weekday)
    assert resolved.trials_per_task == 4
    assert (resolved.daily_max_cost_usd, resolved.attempt_max_cost_usd) == (1.00, 0.15)


def test_cost_defaults_keep_sonnet_for_calibration() -> None:
    assert live().cost_defaults == {"claude-haiku-5-5": 0.004, "claude-sonnet-5-5": 0.04}


def test_the_unscheduled_plan_first_prompt_is_unchanged() -> None:
    config = live().baseline.model_copy(update={"system_prompt": prompt("plan_first.md")})
    assert ExperimentSchedule.config_hash(config) == "d36f55f15a31"


@every_weekday
def test_every_config_survives_the_registry_and_the_publisher(tmp_path: Path, weekday: int) -> None:
    config, digest = track(weekday).variant, TRACKS[weekday][1]
    ResultsStore(tmp_path / "incoming").register_config(digest, config)
    publisher = ResultsPublisher(tmp_path / "repo")
    report = publisher.apply(publisher.plan(tmp_path / "incoming"))  # rejects a hash mismatch
    assert report.copied == [f"configs/{digest}.json"]

    (record,), bad = ResultsStore(tmp_path / "repo").read_configs()
    fields = record.model_dump(exclude={"schema_version", "config_hash", "first_name"})
    rebuilt = AgentConfig(name=record.first_name, **fields)
    assert bad == 0 and rebuilt == config
    assert ExperimentSchedule.config_hash(rebuilt) == record.config_hash == digest
