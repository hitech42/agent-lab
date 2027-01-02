"""ExperimentSchedule against the frozen schedule; test_live_schedule.py guards the live one."""

from datetime import date
from pathlib import Path

import pytest
from runner_support import SCHEDULE_PATH, prices, schedule, write_schedule

from agent_lab.harness.config import AgentConfig
from agent_lab.runner.schedule import ExperimentSchedule, ScheduleError

EXPECTED = {
    "2026-11-02": "model-comparison",
    "2026-11-03": "tool-design",
    "2026-11-04": "context-truncate",
    "2026-11-05": "turn-budget",
    "2026-11-06": "self-verify",
    "2026-11-07": "effort-sweep",
    "2026-11-08": "aa-test",
}


def load(path: Path) -> ExperimentSchedule:
    return ExperimentSchedule.from_yaml(path, prices())


def problems(tmp_path: Path, mutate) -> str:  # type: ignore[no-untyped-def]
    with pytest.raises(ScheduleError) as excinfo:
        load(write_schedule(tmp_path, mutate))
    return str(excinfo.value)


def test_every_weekday_resolves_to_its_track() -> None:
    sched = schedule()
    for day, name in EXPECTED.items():
        assert sched.track_for(date.fromisoformat(day)).track.name == name


def test_baseline_and_defaults() -> None:
    sched = schedule()
    base = sched.baseline
    assert (base.name, base.model, base.tool_set) == ("baseline", "claude-haiku-5-5", "structured")
    assert (base.max_turns, base.context_strategy) == (15, "full")
    assert base.system_prompt.startswith("You are a coding agent")  # the prompt FILE's text
    tuesday = sched.track_for(date(2026, 11, 3))
    assert (tuesday.trials_per_task, tuesday.daily_max_cost_usd) == (4, 1.00)
    assert tuesday.attempt_max_cost_usd == 0.15
    assert sched.cost_defaults == {"claude-haiku-5-5": 0.004, "claude-sonnet-5-5": 0.04}


def test_monday_overrides_the_default_caps() -> None:
    monday = schedule().track_for(date(2026, 11, 2))
    assert monday.variant.model == "claude-sonnet-5-5"
    assert (monday.daily_max_cost_usd, monday.attempt_max_cost_usd) == (3.00, 0.50)
    assert monday.baseline.model == "claude-haiku-5-5"


def test_variants_override_only_what_they_say() -> None:
    sched = schedule()
    base = sched.baseline
    tool = sched.track_for(date(2026, 11, 3)).variant
    assert tool.tool_set == "bash_only" and tool.max_turns == base.max_turns
    turns = sched.track_for(date(2026, 11, 5)).variant
    assert turns.max_turns == 6 and turns.tool_set == base.tool_set
    truncate = sched.track_for(date(2026, 11, 4)).variant
    assert truncate.system_prompt == base.system_prompt and truncate.max_turns == base.max_turns
    verify = sched.track_for(date(2026, 11, 6)).variant
    assert "re-read every change" in verify.system_prompt


def test_variant_is_named_after_its_track() -> None:
    assert schedule().track_for(date(2026, 11, 3)).variant.name == "tool-design"


def test_track_by_name_and_unknown_name() -> None:
    sched = schedule()
    assert sched.track_named("tool-design").weekday == 2
    with pytest.raises(ScheduleError, match="unknown track 'nope'"):
        sched.track_named("nope")


def test_aa_test_variant_is_identical_to_the_baseline() -> None:
    sunday = schedule().track_for(date(2026, 11, 8))
    hash_of = ExperimentSchedule.config_hash
    assert hash_of(sunday.baseline) == hash_of(sunday.variant)
    assert sunday.baseline.name != sunday.variant.name  # renaming never changes the hash


# --- validation ------------------------------------------------------------------------


def test_override_that_is_not_an_agentconfig_field(tmp_path: Path) -> None:
    text = problems(tmp_path, lambda raw: raw["tracks"][4]["variant"].update({"temperature": 0.2}))
    assert "track 4 (turn-budget)" in text and "temperature" in text


def test_unregistered_model(tmp_path: Path) -> None:
    text = problems(tmp_path, lambda raw: raw["tracks"][1]["variant"].update({"model": "gpt-9"}))
    assert "gpt-9" in text and "pricing.yaml" in text


def test_invalid_literal_value(tmp_path: Path) -> None:
    text = problems(tmp_path, lambda raw: raw["tracks"][2]["variant"].update({"tool_set": "magic"}))
    assert "tool_set" in text


@pytest.mark.parametrize(
    "variant",
    [
        {"context_strategy": "summarize"},  # parameters missing
        {"context_strategy": "truncate_tool_outputs"},
        {"context_strategy": "truncate_tool_outputs", "context_keep_last": 0},
        {"context_keep_last": 2},  # parameter without a strategy that takes it
        {
            "context_strategy": "summarize",
            "context_keep_last": 4,
            "context_after_turns": 4,
            "context_summary_max_tokens": 300,
        },
    ],
)
def test_context_parameters_must_match_the_strategy(
    tmp_path: Path, variant: dict[str, object]
) -> None:
    text = problems(tmp_path, lambda raw: raw["tracks"][2]["variant"].update(variant))
    assert "track 2 (tool-design)" in text and "context" in text


def test_summarize_with_all_its_parameters_is_valid(tmp_path: Path) -> None:
    path = write_schedule(
        tmp_path,
        lambda raw: raw["tracks"][2]["variant"].update(
            {
                "context_strategy": "summarize",
                "context_keep_last": 2,
                "context_after_turns": 4,
                "context_summary_max_tokens": 400,
            }
        ),
    )
    variant = load(path).track_for(date(2026, 11, 3)).variant
    assert (variant.context_after_turns, variant.context_keep_last) == (4, 2)


def test_missing_prompt_file(tmp_path: Path) -> None:
    text = problems(
        tmp_path, lambda raw: raw["tracks"][4]["variant"].update({"system_prompt": "ghost.md"})
    )
    assert "ghost.md" in text and "does not exist" in text


def test_name_cannot_be_overridden(tmp_path: Path) -> None:
    text = problems(tmp_path, lambda raw: raw["tracks"][4]["variant"].update({"name": "x"}))
    assert "'name' cannot be overridden" in text


def test_missing_weekday(tmp_path: Path) -> None:
    text = problems(tmp_path, lambda raw: raw["tracks"].pop(7))
    assert "exactly one entry per ISO weekday 1-7" in text


def test_weekday_outside_range(tmp_path: Path) -> None:
    text = problems(tmp_path, lambda raw: raw["tracks"].update({8: raw["tracks"][1]}))
    assert "exactly one entry per ISO weekday" in text


def test_duplicate_weekday_in_the_yaml(tmp_path: Path) -> None:
    path = write_schedule(tmp_path, lambda raw: None)
    text = path.read_text() + "\n  3:\n    name: again\n    question: dup\n    variant: {}\n"
    path.write_text(text)
    with pytest.raises(ScheduleError, match="duplicate key 3"):
        load(path)


def test_same_name_with_a_different_definition(tmp_path: Path) -> None:
    def reuse(raw) -> None:  # type: ignore[no-untyped-def]
        raw["tracks"][6] = {
            **raw["tracks"][2],
            "variant": {"tool_set": "bash_only", "max_turns": 9},
        }

    text = problems(tmp_path, reuse)
    assert "name 'tool-design' is reused with a different definition" in text


def test_a_name_may_repeat_only_with_an_identical_definition(tmp_path: Path) -> None:
    path = write_schedule(tmp_path, lambda raw: raw["tracks"].update({6: raw["tracks"][2]}))
    assert load(path).track_for(date(2026, 11, 7)).track.name == "tool-design"


def test_cost_default_required_for_every_model_used(tmp_path: Path) -> None:
    text = problems(tmp_path, lambda raw: raw["cost_defaults"].pop("claude-sonnet-5-5"))
    assert "cost_defaults has no entry for model 'claude-sonnet-5-5'" in text


def test_all_problems_are_reported_together(tmp_path: Path) -> None:
    def mutate(raw) -> None:  # type: ignore[no-untyped-def]
        raw["tracks"][1]["variant"]["model"] = "gpt-9"
        raw["tracks"][2]["variant"]["tool_set"] = "magic"

    text = problems(tmp_path, mutate)
    assert "gpt-9" in text and "tool_set" in text


def test_unknown_top_level_key_and_bad_caps(tmp_path: Path) -> None:
    assert "extra" in problems(tmp_path / "a", lambda raw: raw.update({"surprise": 1})).lower()
    assert "daily_max_cost_usd" in problems(
        tmp_path / "b", lambda raw: raw["defaults"].update({"daily_max_cost_usd": 0})
    )


def test_missing_file_is_a_schedule_error(tmp_path: Path) -> None:
    with pytest.raises(ScheduleError):
        load(tmp_path / "nope.yaml")


# --- config_hash -----------------------------------------------------------------------


def config(**changes: object) -> AgentConfig:
    base = schedule().baseline
    return base.model_copy(update=changes)


def test_hash_is_twelve_hex_and_stable() -> None:
    digest = ExperimentSchedule.config_hash(config())
    assert len(digest) == 12 and int(digest, 16) >= 0
    assert digest == ExperimentSchedule.config_hash(config())
    assert digest == ExperimentSchedule.config_hash(schedule().baseline)


def test_hash_is_pinned_so_accidental_changes_to_the_scheme_are_noticed() -> None:
    fixed = AgentConfig(
        name="anything",
        model="m",
        system_prompt="p",
        effort="medium",
        tool_set="structured",
        max_turns=1,
        max_tokens_per_call=2,
        tool_output_max_chars=3,
    )
    # Changing this value means every historical config_hash stops matching new runs.
    assert ExperimentSchedule.config_hash(fixed) == "2e9f929c5def"
    again = fixed.model_copy(update={"name": "other"})
    assert ExperimentSchedule.config_hash(fixed) == "2e9f929c5def"
    assert ExperimentSchedule.config_hash(again) == "2e9f929c5def"


@pytest.mark.parametrize(
    "change",
    [
        {"model": "claude-sonnet-5-5"},
        {"effort": "high"},
        {"tool_set": "bash_only"},
        {"max_turns": 14},
        {"max_tokens_per_call": 3999},
        {"tool_output_max_chars": 3999},
        {"system_prompt": "a different prompt"},
        {"context_strategy": "truncate_tool_outputs", "context_keep_last": 2},
        {"context_strategy": "truncate_tool_outputs", "context_keep_last": 3},
        {"cache_messages": None},
        {"cache_messages": False},
    ],
)
def test_hash_changes_with_every_config_field(change: dict[str, object]) -> None:
    assert ExperimentSchedule.config_hash(config(**change)) != ExperimentSchedule.config_hash(
        config()
    )


def test_hash_ignores_the_name_but_not_a_one_character_prompt_edit() -> None:
    assert ExperimentSchedule.config_hash(config(name="renamed")) == ExperimentSchedule.config_hash(
        config()
    )
    edited = config(system_prompt=schedule().baseline.system_prompt + ".")
    assert ExperimentSchedule.config_hash(edited) != ExperimentSchedule.config_hash(config())


def test_frozen_schedule_path_exists() -> None:
    assert SCHEDULE_PATH.is_file()


def test_the_baseline_runs_at_low_effort_with_room_for_long_replies() -> None:
    base = schedule().baseline
    assert (base.effort, base.max_tokens_per_call) == ("low", 16000)
    assert all(
        schedule().track_for(date(2026, 11, d)).baseline == base for d in range(2, 9)
    )  # every track compares against that same baseline


def test_effort_is_required_in_the_baseline(tmp_path: Path) -> None:
    text = problems(tmp_path, lambda raw: raw["baseline"].pop("effort"))
    assert "effort" in text and "Field required" in text


def test_a_track_can_override_effort_with_a_valid_level(tmp_path: Path) -> None:
    path = write_schedule(
        tmp_path, lambda raw: raw["tracks"][4]["variant"].update({"effort": "max"})
    )
    assert load(path).track_for(date(2026, 11, 5)).variant.effort == "max"
    text = problems(
        tmp_path / "bad", lambda raw: raw["tracks"][4]["variant"].update({"effort": "extreme"})
    )
    assert "track 4 (turn-budget)" in text and "effort" in text


def test_every_track_name_is_unique_in_the_frozen_schedule() -> None:
    names = [schedule().track_for(date(2026, 11, d)).track.name for d in range(2, 9)]
    assert len(set(names)) == 7 and names.count("tool-design") == 1


def test_saturday_sweeps_effort_and_monday_compares_models_at_the_same_effort() -> None:
    saturday = schedule().track_for(date(2026, 11, 7))
    assert saturday.track.name == "effort-sweep"
    assert (saturday.baseline.effort, saturday.variant.effort) == ("low", "medium")
    assert saturday.variant.model == saturday.baseline.model == "claude-haiku-5-5"
    assert saturday.variant.tool_set == saturday.baseline.tool_set
    monday = schedule().track_for(date(2026, 11, 2))
    assert monday.variant.effort == monday.baseline.effort == "low"


def uncached(config: AgentConfig) -> AgentConfig:
    """The config as it was before message caching existed (the field absent, i.e. None)."""
    return config.model_copy(update={"cache_messages": None})


def test_every_hash_that_ran_before_message_caching_is_unchanged() -> None:
    """Results already in results/ carry these hashes; a None cache_messages must not alter them."""
    sched = schedule()
    hash_of = ExperimentSchedule.config_hash
    assert hash_of(uncached(sched.baseline)) == "0d83bf23c762"
    pinned = {
        "model-comparison": "a39f80189bd1",
        "tool-design": "dc66825c56db",
        "context-truncate": "3a27c9a4c761",
        "turn-budget": "af7fb1581948",
        "self-verify": "b9f0162f65dc",
        "effort-sweep": "3016aba7e85c",
        "aa-test": "0d83bf23c762",
    }
    for name, expected in pinned.items():
        assert hash_of(uncached(sched.track_named(name).variant)) == expected, name
    plan_first = (SCHEDULE_PATH.parent / "prompts" / "plan_first.md").read_text().strip()
    unscheduled = uncached(sched.baseline).model_copy(update={"system_prompt": plan_first})
    assert hash_of(unscheduled) == "7f8e50e2ce25"  # the track left the schedule, the file stays


def test_the_frozen_baseline_caches_messages_and_every_track_inherits_it() -> None:
    sched = schedule()
    assert sched.baseline.cache_messages is True
    for name in ("model-comparison", "tool-design", "context-truncate", "turn-budget"):
        assert sched.track_named(name).variant.cache_messages is True, name
    for name in ("self-verify", "effort-sweep", "aa-test"):
        assert sched.track_named(name).variant.cache_messages is True, name


def test_the_hashes_with_message_caching_are_pinned_and_start_new_series() -> None:
    """Turning caching on changed every scheduled hash on purpose (then a configuration freeze)."""
    sched = schedule()
    hash_of = ExperimentSchedule.config_hash
    assert hash_of(sched.baseline) == "f7dddf5269a8"
    pinned = {
        "model-comparison": "a08eba792e5e",
        "tool-design": "371efa20a8b7",
        "context-truncate": "0e51521e6169",
        "turn-budget": "69fcff5566d5",
        "self-verify": "93ee6f37066f",
        "effort-sweep": "386ac61db6bc",
        "aa-test": "f7dddf5269a8",  # identical configs still hash alike
    }
    for name, expected in pinned.items():
        assert hash_of(sched.track_named(name).variant) == expected, name
    plan_first = (SCHEDULE_PATH.parent / "prompts" / "plan_first.md").read_text().strip()
    assert (
        hash_of(sched.baseline.model_copy(update={"system_prompt": plan_first})) == "d36f55f15a31"
    )


def test_none_true_and_false_are_three_different_hashes() -> None:
    hash_of = ExperimentSchedule.config_hash
    base = schedule().baseline
    hashes = {hash_of(base.model_copy(update={"cache_messages": v})) for v in (None, True, False)}
    assert len(hashes) == 3


def test_thursday_is_turn_budget_and_wednesday_truncates() -> None:
    sched = schedule()
    wed = sched.track_for(date(2026, 11, 4)).variant
    assert (wed.context_strategy, wed.context_keep_last) == ("truncate_tool_outputs", 2)
    assert sched.track_for(date(2026, 11, 5)).track.name == "turn-budget"
