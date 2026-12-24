"""The air-conditioning mode-conflict blueprint, run as a real automation in Home Assistant.

Three units share one outdoor unit. On a heat-pump VRF or ducted system they cannot heat and cool
at once: a unit left on heat while others cool stalls them all (on one installation, three hours
on a 37 C afternoon). The blueprint only reads the units and never changes one. Time is frozen and
moved on a minute at a time.
"""

from __future__ import annotations

import asyncio
import shutil
from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import async_fire_time_changed

BLUEPRINT = Path(__file__).resolve().parents[1] / "blueprints/automation/david00769/ac_mode_conflict.yaml"
LIVING, GREAT, DINING = "climate.living_room", "climate.great_room", "climate.dining_room"
CLOCK: dict = {}


@pytest.fixture(autouse=True)
def _clock(freezer):
    freezer.move_to("2026-01-01T01:00:00+00:00")
    CLOCK["f"] = freezer


class Calls:
    def __init__(self, hass: HomeAssistant) -> None:
        self.notify, self.created, self.dismissed, self.climate = [], [], [], []
        # Event-loop callbacks: as plain functions they ran in the thread pool, which a slow runner's
        # first test did not wait for (issue #2, red on GitHub 22-24 Dec).
        hass.services.async_register("notify", "phone", callback(lambda c: self.notify.append(dict(c.data))))
        hass.services.async_register("persistent_notification", "create", callback(lambda c: self.created.append(dict(c.data))))
        hass.services.async_register("persistent_notification", "dismiss", callback(lambda c: self.dismissed.append(dict(c.data))))
        for svc in ("set_hvac_mode", "turn_off", "turn_on", "set_temperature"):
            hass.services.async_register("climate", svc, callback(lambda c: self.climate.append(dict(c.data))))


async def _setup(hass: HomeAssistant, tmp_path: Path, notify: str = "notify.phone", extra: dict | None = None,
                 temps: dict | None = None, **modes: str) -> Calls:
    hass.config.config_dir = str(tmp_path)
    target = tmp_path / "blueprints/automation/david00769"
    target.mkdir(parents=True)
    shutil.copy(BLUEPRINT, target / BLUEPRINT.name)
    for e, name in ((LIVING, "Living Room AC"), (GREAT, "Great Room AC"), (DINING, "Dining Room AC")):
        attrs = {"friendly_name": name}
        if temps and e in temps:
            attrs["current_temperature"] = temps[e]
        hass.states.async_set(e, modes.get(e.split(".")[1], "cool"), attrs)
    assert await async_setup_component(hass, "homeassistant", {})
    calls = Calls(hass)
    assert await async_setup_component(hass, "automation", {"automation": {"use_blueprint": {
        "path": f"david00769/{BLUEPRINT.name}",
        "input": {"units": [LIVING, GREAT, DINING], "alert_minutes": 5, "notify_action": notify, **(extra or {})}}}})
    await hass.async_block_till_done()
    return calls


def _set(hass: HomeAssistant, entity: str, mode: str) -> None:
    hass.states.async_set(entity, mode, hass.states.get(entity).attributes)


async def _advance(hass: HomeAssistant, minutes: int) -> None:
    for _ in range(minutes):
        CLOCK["f"].tick(timedelta(minutes=1))
        async_fire_time_changed(hass, fire_all=False)
        for _ in range(200):
            await asyncio.sleep(0)


async def test_a_unit_on_heat_while_others_cool_is_reported_after_the_delay(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path)
    _set(hass, LIVING, "heat")
    await _advance(hass, 4)
    assert calls.notify == [] and calls.created == []          # not before the delay
    await _advance(hass, 2)
    assert len(calls.notify) == 1 and len(calls.created) == 1
    msg = calls.notify[0]["message"]
    assert "Living Room AC" in msg and "heat" in msg and "Great Room AC" in msg and "Dining Room AC" in msg
    await _advance(hass, 30)
    assert len(calls.notify) == 1                              # once per conflict
    assert calls.climate == []                                 # never changes a unit


async def test_a_short_blip_is_not_reported(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path)
    _set(hass, LIVING, "heat")
    await _advance(hass, 3)
    _set(hass, LIVING, "cool")
    await _advance(hass, 10)
    assert calls.notify == [] and calls.created == []


async def test_resolved_is_reported_and_the_notification_cleared(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path)
    _set(hass, LIVING, "heat")
    await _advance(hass, 6)
    _set(hass, LIVING, "off")
    await _advance(hass, 2)
    assert len(calls.notify) == 2 and "resolved" in calls.notify[1]["title"].lower()
    assert len(calls.dismissed) == 1


async def test_the_minority_is_named_when_most_units_heat(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, living_room="heat", great_room="heat", dining_room="heat")
    _set(hass, DINING, "dry")
    await _advance(hass, 6)
    assert len(calls.notify) == 1 and calls.notify[0]["message"].startswith("Dining Room AC is on dry")


@pytest.mark.parametrize("mode", ["heat_cool", "fan_only", "off", "unavailable", "unknown"])
async def test_modes_that_do_not_conflict(hass: HomeAssistant, tmp_path: Path, mode: str) -> None:
    calls = await _setup(hass, tmp_path)
    _set(hass, LIVING, mode)
    await _advance(hass, 10)
    assert calls.notify == [] and calls.created == []


async def test_without_a_notify_action_the_notification_still_appears(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, notify="")
    _set(hass, LIVING, "heat")
    await _advance(hass, 6)
    assert calls.notify == [] and len(calls.created) == 1



# Auto-resolve (opt-in, 23 Dec 2026): after `resolve_after_minutes` of conflict, the units on the
# losing side are switched to the majority's mode. Nothing else about them is changed.
CONN = "binary_sensor.bridge_connection_state"


def _modes_set(calls: Calls) -> list[tuple]:
    return [(c["entity_id"], c["hvac_mode"]) for c in calls.climate if "hvac_mode" in c]


async def test_auto_resolve_switches_the_odd_unit_to_the_majority_mode(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, extra={"resolve_after_minutes": 10})
    _set(hass, LIVING, "heat")
    await _advance(hass, 6)
    assert len(calls.notify) == 1 and "10 minutes" in calls.notify[0]["message"]
    await _advance(hass, 3)
    assert calls.climate == []                                  # not before 10 minutes
    await _advance(hass, 2)
    assert _modes_set(calls) == [([LIVING], "cool")] or _modes_set(calls) == [(LIVING, "cool")]
    assert len(calls.climate) == 1                               # only the mode, only that unit
    assert "Switched Living Room AC from heat to cool" in calls.notify[1]["message"]
    _set(hass, LIVING, "cool")
    await _advance(hass, 3)
    assert calls.notify[-1]["title"] == "Air-conditioning mode conflict resolved"
    assert len(calls.notify) == 3


async def test_auto_resolve_turns_off_a_unit_night_time_ac_owns_instead_of_heating_it(hass: HomeAssistant, tmp_path: Path) -> None:
    # Issue #1: two units heat in the evening, Night time AC starts the bedroom (here Living) in cool.
    # Heat wins 2 to 1, but the owned unit must never be set to heat: it is switched off.
    flag = "input_boolean.living_owned"
    calls = await _setup(hass, tmp_path, extra={"resolve_after_minutes": 10, "owned_units": [DINING, LIVING],
                                                "owned_flags": ["input_boolean.dining_owned", flag]},
                         great_room="heat", dining_room="heat", living_room="off")
    hass.states.async_set(flag, "on")
    hass.states.async_set("input_boolean.dining_owned", "off")
    _set(hass, LIVING, "cool")
    await _advance(hass, 11)
    assert _modes_set(calls) in ([([LIVING], "off")], [(LIVING, "off")])        # never ([LIVING], "heat")
    assert "Turned off Living Room AC: another automation was running it" in calls.notify[1]["message"]
    assert "Switched" not in calls.notify[1]["message"]


async def test_auto_resolve_on_a_tie_goes_by_the_room_temperature(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, extra={"resolve_after_minutes": 10}, dining_room="off",
                         temps={LIVING: 26.0, GREAT: 27.0})
    _set(hass, LIVING, "heat")
    await _advance(hass, 11)
    assert [str(m) for m in _modes_set(calls)] in ([str(([LIVING], "cool"))], [str((LIVING, "cool"))])


async def test_auto_resolve_waits_while_the_bridge_is_not_connected(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, extra={"resolve_after_minutes": 10, "connection_entity": CONN})
    hass.states.async_set(CONN, "off")
    _set(hass, LIVING, "heat")
    await _advance(hass, 20)
    assert calls.climate == []                                   # the modes may be stale
    assert any("not connected" in n["message"] for n in calls.notify)


@pytest.mark.parametrize("empty", ["", None])
async def test_an_empty_connection_sensor_means_no_such_signal(hass: HomeAssistant, tmp_path: Path, empty) -> None:
    # The entity selector may hand the blueprint "" or nothing at all; neither may block the switch.
    calls = await _setup(hass, tmp_path, extra={"resolve_after_minutes": 10, "connection_entity": empty})
    _set(hass, LIVING, "heat")
    await _advance(hass, 11)
    assert len(_modes_set(calls)) == 1


async def test_auto_resolve_says_so_when_the_switch_does_not_take(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, extra={"resolve_after_minutes": 10})
    _set(hass, LIVING, "heat")
    await _advance(hass, 17)                                     # the unit stays on heat
    assert len(_modes_set(calls)) == 1
    assert "did not take" in calls.notify[-1]["message"]


async def test_without_auto_resolve_nothing_is_changed(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path)
    _set(hass, LIVING, "heat")
    await _advance(hass, 60)
    assert calls.climate == []


# A conflict already there when the automation loads (a Home Assistant restart, or a reload of a
# changed automation) has no false-to-true change for the trigger to see. Probed 23 Dec 2026: no
# alert in 60 minutes. A 5-minute sweep picks up a conflict the automation has not acted on.
async def test_a_conflict_already_there_at_load_is_reported(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, living_room="heat")
    await _advance(hass, 12)
    assert len(calls.notify) == 1 and "Living Room AC" in calls.notify[0]["message"]
    await _advance(hass, 60)
    assert len(calls.notify) == 1                              # once
    _set(hass, LIVING, "cool")
    await _advance(hass, 3)
    assert calls.notify[-1]["title"] == "Air-conditioning mode conflict resolved"


async def test_a_conflict_already_there_at_load_is_auto_resolved(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, extra={"resolve_after_minutes": 10}, living_room="heat")
    await _advance(hass, 25)
    assert len(_modes_set(calls)) == 1


# With no conflict, every sweep must stop at its conditions without an error. The variables are
# rendered before the conditions, and `odd` is then empty (live, 24 Dec 2026: "no element 0" in
# every 5-minute trace after the sweep was deployed).
async def test_a_sweep_with_no_conflict_runs_without_an_error(hass: HomeAssistant, tmp_path: Path,
                                                              caplog: pytest.LogCaptureFixture) -> None:
    calls = await _setup(hass, tmp_path)
    await _advance(hass, 12)
    assert calls.notify == [] and calls.created == []
    assert [r.getMessage() for r in caplog.records if r.levelname == "ERROR"] == []
