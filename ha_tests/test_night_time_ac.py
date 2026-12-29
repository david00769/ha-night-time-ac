"""The Night time AC blueprint, run as a real automation in Home Assistant.

The unit is a fake that does what it is told, unless a test tells it to drop a command. Time is
frozen and moved on a minute at a time. Every entity id starts with a digit, as some real ones do:
a template that builds `states.sensor.01abc` from an input would fail here and not in a tidier test.
"""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import async_fire_time_changed

BLUEPRINT = Path(__file__).resolve().parents[1] / "blueprints/automation/david00769/night_time_ac.yaml"
UNIT, ROOM = "climate.01abc_bedroom", "sensor.01abc_room_temperature"
SWITCH, OWNED, MASTER = "input_boolean.1_room", "input_boolean.1_owned", "input_boolean.1_master"
STORE, LIMIT = "input_text.1_state", "input_number.1_limit"
CLOCK: dict = {}


@pytest.fixture(autouse=True)
def _clock(freezer):
    freezer.move_to("2026-01-01T20:00:00+00:00")
    CLOCK["f"] = freezer


@pytest.fixture(autouse=True)
def _clean_log(request, caplog):
    """No test may leave an error behind, or a record too long for the state store."""
    yield
    records = caplog.get_records("call")
    errors = [r.getMessage() for r in records if r.levelno >= logging.ERROR]
    assert errors == []
    if "too_long" not in request.node.name:
        assert [r.getMessage() for r in records if "Invalid value" in r.getMessage()] == []


class Unit:
    """A fake air conditioner: its state changes as the services say."""

    def __init__(self, hass: HomeAssistant, fan: str, fan_modes: list[str]) -> None:
        self.hass, self.calls, self.drop = hass, [], set()
        self.last_mode = None          # set: comes on in this mode, whatever mode a start asked for
        hass.states.async_set(UNIT, "off", {
            "temperature": 24.0, "current_temperature": 26.0, "fan_mode": fan, "fan_modes": fan_modes,
            "hvac_modes": ["off", "cool", "dry", "heat", "fan_only"], "hvac_action": "cooling",
            "min_temp": 16, "max_temp": 30, "target_temp_step": 0.5, "friendly_name": "Bedroom AC"})
        for service in ("set_hvac_mode", "set_temperature", "set_fan_mode"):
            hass.services.async_register("climate", service, self._handle)
        hass.services.async_register("logbook", "log", callback(lambda call: None))

    @callback
    def _handle(self, call: ServiceCall) -> None:
        data = {k: v for k, v in call.data.items() if k != "entity_id"}
        self.calls.append((call.service, *data.values()))
        if call.service in self.drop:
            return
        mode = data.pop("hvac_mode", None)
        if self.last_mode and mode not in (None, "off") and self.hass.states.get(UNIT).state == "off":
            mode = self.last_mode
        self.set(mode, **data)

    def set(self, mode: str | None = None, **attributes) -> None:
        state = self.hass.states.get(UNIT)
        self.hass.states.async_set(UNIT, mode or state.state, {**state.attributes, **attributes})


async def _setup(hass: HomeAssistant, tmp_path: Path, room: str | None = "23.0", fan: str = "auto",
                 fan_modes: list[str] | None = None, **inputs) -> Unit:
    hass.config.config_dir = str(tmp_path)
    target = tmp_path / "blueprints/automation/david00769"
    target.mkdir(parents=True)
    shutil.copy(BLUEPRINT, target / BLUEPRINT.name)
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "input_boolean", {"input_boolean": {
        "1_room": {"initial": True}, "1_owned": {"initial": False}, "1_master": {"initial": True}}})
    assert await async_setup_component(hass, "input_number", {"input_number": {
        "1_limit": {"min": 16, "max": 30, "step": 0.5, "initial": 22, "unit_of_measurement": "°C"}}})
    assert await async_setup_component(hass, "input_datetime", {"input_datetime": {
        "1_start": {"has_time": True, "initial": "00:00"}, "1_end": {"has_time": True, "initial": "23:59"}}})
    assert await async_setup_component(hass, "input_text", {"input_text": {"1_state": {"max": 255, "initial": "{}"}}})
    if room is not None:
        hass.states.async_set(ROOM, room)
    unit = Unit(hass, fan, fan_modes or ["auto", "low", "medium", "high"])
    assert await async_setup_component(hass, "automation", {"automation": {"use_blueprint": {
        "path": f"david00769/{BLUEPRINT.name}",
        "input": {"climate": UNIT, "room_temperature": ROOM if room is not None else "", "room_switch": SWITCH,
                  "owned": OWNED, "state": STORE, "master_switch": MASTER, "limit": LIMIT,
                  "start_time": "input_datetime.1_start", "end_time": "input_datetime.1_end", **inputs}}}})
    await hass.async_block_till_done()
    assert [hass.states.get(e).state for e in hass.states.async_entity_ids("automation")] == ["on"]
    return unit


async def _advance(hass: HomeAssistant, minutes: int) -> list[dict]:
    """Move time on, and return the state store as it stood after each minute."""
    seen = []
    for _ in range(minutes):
        CLOCK["f"].tick(timedelta(minutes=1))
        async_fire_time_changed(hass, fire_all=False)
        for _ in range(200):
            await asyncio.sleep(0)
        text = hass.states.get(STORE).state
        assert len(text) <= 255
        seen.append(json.loads(text))
    return seen


def _owned(hass: HomeAssistant) -> bool:
    return hass.states.get(OWNED).state == "on"


async def _started(hass: HomeAssistant, tmp_path: Path) -> Unit:
    unit = await _setup(hass, tmp_path)
    await _advance(hass, 9)
    assert _owned(hass) and hass.states.get(UNIT).state == "cool"
    assert json.loads(hass.states.get(STORE).state)["settled"] is True
    return unit


async def test_a_warm_room_starts_after_the_hold_and_settles(hass: HomeAssistant, tmp_path: Path) -> None:
    unit = await _setup(hass, tmp_path)
    await _advance(hass, 4)
    assert unit.calls == []
    await _advance(hass, 5)
    assert unit.calls == [("set_hvac_mode", "cool"), ("set_temperature", 22.0)]
    assert _owned(hass) and json.loads(hass.states.get(STORE).state)["settled"] is True


async def test_a_reading_that_stopped_arriving_does_not_start_the_unit(hass: HomeAssistant, tmp_path: Path) -> None:
    unit = await _setup(hass, tmp_path, room_stale_minutes=3)
    await _advance(hass, 10)
    assert unit.calls == []
    for _ in range(9):                                   # the same value, reported again each minute
        hass.states.async_set(ROOM, "23.0")
        await _advance(hass, 1)
    assert unit.calls[:1] == [("set_hvac_mode", "cool")]


async def test_at_the_limit_it_stops_and_puts_the_setpoint_back(hass: HomeAssistant, tmp_path: Path) -> None:
    unit = await _started(hass, tmp_path)
    unit.calls.clear()
    hass.states.async_set(ROOM, "22.0")
    await _advance(hass, 5)
    assert unit.calls == [("set_hvac_mode", "off"), ("set_temperature", 24.0)]
    assert not _owned(hass) and hass.states.get(UNIT).state == "off"


async def test_a_persons_setpoint_is_handed_back(hass: HomeAssistant, tmp_path: Path) -> None:
    unit = await _started(hass, tmp_path)
    unit.calls.clear()
    unit.set(temperature=19.0)
    await _advance(hass, 5)
    assert not _owned(hass) and json.loads(hass.states.get(STORE).state) == {"released": True}
    hass.states.async_set(ROOM, "20.0")
    await _advance(hass, 5)
    assert unit.calls == [] and hass.states.get(UNIT).state == "cool"


CARRY_ON = {"dry_is_cooling": True, "carry_on_until": "23:00:00"}


@pytest.mark.parametrize("last_mode", ["dry", "heat"])
async def test_a_unit_that_comes_on_in_its_last_mode_is_set_to_cool(hass: HomeAssistant, tmp_path: Path, last_mode) -> None:
    unit = await _setup(hass, tmp_path)
    unit.last_mode = last_mode
    await _advance(hass, 12)
    assert hass.states.get(UNIT).state == "cool" and _owned(hass)
    assert json.loads(hass.states.get(STORE).state)["settled"] is True


async def test_a_dry_start_switched_off_by_someone_starts_again(hass: HomeAssistant, tmp_path: Path) -> None:
    """The night of 29 December: on in dry, off two hours later, and the room warmed up again."""
    unit = await _setup(hass, tmp_path, **CARRY_ON)
    unit.last_mode = "dry"
    await _advance(hass, 30)
    assert hass.states.get(UNIT).state == "dry" and _owned(hass)
    unit.set("off")
    await _advance(hass, 8)
    assert not _owned(hass) and hass.states.get(UNIT).attributes["temperature"] == 24.0
    await _advance(hass, 22)
    assert _owned(hass) and hass.states.get(UNIT).state == "dry"
    hass.states.async_set(ROOM, "22.0")
    await _advance(hass, 5)
    assert not _owned(hass) and hass.states.get(UNIT).state == "off"


async def test_a_persons_setpoint_and_fan_are_kept_while_carrying_on(hass: HomeAssistant, tmp_path: Path) -> None:
    unit = await _setup(hass, tmp_path, **CARRY_ON)
    await _advance(hass, 9)
    unit.calls.clear()
    unit.set(temperature=19.0, fan_mode="high")
    await _advance(hass, 20)
    assert unit.calls == [] and _owned(hass)
    hass.states.async_set(ROOM, "22.0")
    await _advance(hass, 5)
    assert unit.calls == [("set_hvac_mode", "off"), ("set_temperature", 24.0)] and not _owned(hass)


async def test_after_the_chosen_time_a_change_ends_the_night(hass: HomeAssistant, tmp_path: Path) -> None:
    unit = await _setup(hass, tmp_path, dry_is_cooling=True, carry_on_until="00:01:00")
    await _advance(hass, 9)
    unit.set("off")
    await _advance(hass, 40)
    assert json.loads(hass.states.get(STORE).state) == {"released": True}
    assert hass.states.get(UNIT).state == "off"


async def test_a_wiped_store_still_ends_with_the_unit_off(hass: HomeAssistant, tmp_path: Path) -> None:
    await _started(hass, tmp_path)
    await hass.services.async_call("input_text", "set_value", {"entity_id": STORE, "value": ""}, blocking=True)
    await _advance(hass, 5)
    assert not _owned(hass) and hass.states.get(UNIT).state == "off"


async def _probe_to_stop(hass: HomeAssistant, tmp_path: Path, fan: str, probe_fan: str) -> tuple[Unit, list[dict]]:
    """A probe reads hot, cools and stops, leaving every note it can in the store on the way.

    The setpoint is nudged and put back (a change marked, then cleared), the unit goes idle, and
    the command that puts the fan back is dropped, so the send time is still there at the stop.
    """
    unit = await _setup(hass, tmp_path, room=None, fan=fan, fan_modes=[fan, probe_fan],
                        probe_every_minutes=30, probe_fan=probe_fan)
    seen = await _advance(hass, 10)
    assert hass.states.get(UNIT).state == "cool" and seen[-1]["settled"] is True
    unit.set(temperature=19.0)
    seen += await _advance(hass, 1)
    unit.set(temperature=22.0)
    seen += await _advance(hass, 1)
    unit.drop.add("set_fan_mode")
    unit.set(hvac_action="idle")
    seen += await _advance(hass, 20)
    assert hass.states.get(UNIT).state == "off" and not _owned(hass)
    return unit, seen


async def test_the_longest_record_fits_the_state_store(hass: HomeAssistant, tmp_path: Path) -> None:
    _, seen = await _probe_to_stop(hass, tmp_path, "a" * 20, "b" * 20)
    fullest = next(s for s in seen if s.get("stopping"))
    assert set(fullest) == {"temperature", "fan", "expected", "commanded_at", "settled", "last_probe_at",
                            "running_fan", "changed_since", "idle_since", "fan_sent", "stopping"}


async def test_a_record_too_long_to_save_still_switches_the_unit_off(hass: HomeAssistant, tmp_path: Path,
                                                                      caplog) -> None:
    unit, _ = await _probe_to_stop(hass, tmp_path, "a" * 40, "b" * 40)
    assert "Invalid value" in caplog.text                      # some notes were not saved
    assert ("set_hvac_mode", "off") in unit.calls


WINDOW = "binary_sensor.01abc_window"


async def _with_window(hass: HomeAssistant, tmp_path: Path, window: str = "on", **inputs) -> tuple[Unit, list[dict]]:
    """A room with a window and a notify action, and the messages that were sent."""
    pushes: list[dict] = []
    hass.states.async_set(WINDOW, window, {"friendly_name": "Bedroom window"})
    hass.services.async_register("notify", "phone", callback(lambda call: pushes.append(dict(call.data))))
    unit = await _setup(hass, tmp_path, windows=[WINDOW], **{"notify_action": "notify.phone", **inputs})
    return unit, pushes


async def test_an_open_window_that_blocks_a_start_is_told_once(hass: HomeAssistant, tmp_path: Path) -> None:
    unit, pushes = await _with_window(hass, tmp_path)
    await _advance(hass, 5)
    assert pushes == []                                  # over the limit, but not for long enough yet
    await _advance(hass, 60)
    assert len(pushes) == 1 and unit.calls == []
    assert pushes[0]["title"] == "Night time AC"
    assert "Bedroom AC" in pushes[0]["message"] and "Bedroom window" in pushes[0]["message"]
    assert "23.0" in pushes[0]["message"] and "22.0" in pushes[0]["message"]


async def test_once_a_night_even_after_a_run_and_again_the_next_night(hass: HomeAssistant, tmp_path: Path) -> None:
    unit, pushes = await _with_window(hass, tmp_path)
    await _advance(hass, 10)
    hass.states.async_set(WINDOW, "off")
    await _advance(hass, 15)
    assert _owned(hass) and hass.states.get(UNIT).state == "cool"      # closing it starts the unit
    hass.states.async_set(WINDOW, "on")
    await _advance(hass, 60)
    assert not _owned(hass) and hass.states.get(UNIT).state == "off"
    assert len(pushes) == 1
    for end, minutes in (("00:01:00", 3), ("23:59:00", 10)):           # the hours end, then begin again
        await hass.services.async_call("input_datetime", "set_datetime",
                                       {"entity_id": "input_datetime.1_end", "time": end}, blocking=True)
        await _advance(hass, minutes)
    assert len(pushes) == 2


@pytest.mark.parametrize("case", ["no notify action", "cool room", "no reading", "window unavailable", "unit running",
                                  "room not selected"])
async def test_nothing_is_told_when_the_window_is_not_what_blocks_it(hass: HomeAssistant, tmp_path: Path,
                                                                     case: str) -> None:
    unit, pushes = await _with_window(hass, tmp_path, "unavailable" if case == "window unavailable" else "on",
                                      **({"notify_action": ""} if case == "no notify action" else {}))
    if case == "cool room":
        hass.states.async_set(ROOM, "22.2")
    elif case == "no reading":
        hass.states.async_set(ROOM, "unavailable")
    elif case == "unit running":
        unit.set("cool")
    elif case == "room not selected":
        await hass.services.async_call("input_boolean", "turn_off", {"entity_id": SWITCH}, blocking=True)
    seen = await _advance(hass, 30)
    assert pushes == [] and unit.calls == [] and seen[-1] == {}
