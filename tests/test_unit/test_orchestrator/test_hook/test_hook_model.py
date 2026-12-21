"""Copyright (c) 2025, RTE (www.rte-france.com)

SPDX-License-Identifier: MPL-2.0
This file is part of the ATLAS project.
"""

import pytest
from pydantic import ValidationError

from atlas.orchestrator.hook.hook import Hook, HookDates, HookPosition
from atlas.timing import build_datetime


def test_full_declaration():
    hook = Hook.model_validate(
        {
            "name": "noise_load_forecast_da",
            "hook": "add_noise",
            "when": "before",
            "at": {"task": "day_ahead"},
            "priority": 1,
            "dates": {"from": "2025-01-01 00:00:00", "until": "2025-03-31 00:00:00"},
            "params": {"sigma": 0.05, "seed": 42},
        }
    )

    assert hook.at == HookPosition(task="day_ahead")
    assert hook.dates == HookDates(
        from_=build_datetime("2025-01-01 00:00:00"), until=build_datetime("2025-03-31 00:00:00")
    )
    assert hook.params == {"sigma": 0.05, "seed": 42}


def test_minimal_declaration_is_a_global_hook_active_on_every_date():
    hook = Hook.model_validate({"name": "trace", "hook": "trace", "when": "after"})

    assert hook.at is None
    assert hook.dates is None
    assert hook.priority is None
    assert hook.params == {}


def test_unknown_when_raises():
    with pytest.raises(ValidationError, match="when"):
        Hook.model_validate({"name": "trace", "hook": "trace", "when": "during"})


def test_unknown_key_raises():
    """A misspelled or removed key (here `frequency`) must not be silently ignored."""
    with pytest.raises(ValidationError, match="frequency"):
        Hook.model_validate(
            {
                "name": "trace",
                "hook": "trace",
                "when": "after",
                "dates": {"from": "2025-01-01 00:00:00", "until": "2025-01-02 00:00:00", "frequency": "1d"},
            }
        )


def test_position_needs_a_task_or_a_step():
    with pytest.raises(ValidationError, match="'task', a 'step' or both"):
        HookPosition()


def test_until_before_from_raises():
    with pytest.raises(ValidationError, match="before its 'from' date"):
        HookDates.model_validate({"from": "2025-01-02 00:00:00", "until": "2025-01-01 00:00:00"})


def test_single_date_is_allowed():
    dates = HookDates.model_validate({"from": "2025-01-01 00:00:00", "until": "2025-01-01 00:00:00"})

    assert dates.from_ == dates.until
