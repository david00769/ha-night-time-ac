"""The GSSSmartAC bridge watchdog blueprint, run as a real automation in Home Assistant.

The bridge is a fake MQTT device with a Safe Mode select, a Restart and an Upgrade button,
reset-reason and up-time sensors and two climate units. Its entities have deliberately odd
names: the blueprint must find them by role on the device, as it must after a firmware upgrade
renames them. A second MQTT device (like Zigbee2MQTT) also has a "_restart" button, which must
never be pressed. Time is frozen and moved on a minute at a time.
"""

from __future__ import annotations

import asyncio
import shutil
from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

BLUEPRINT = Path(__file__).resolve().parents[1] / "blueprints/automation/david00769/gssmartac_bridge_watchdog.yaml"
SAFE, RESTART, UPGRADE = "select.hvac_box_7_safemode", "button.hvac_box_7_restart", "button.hvac_box_7_upgrade"
REASON, UP = "sensor.hvac_box_7_reset_reason", "sensor.hvac_box_7_up_time"
CONN = "binary_sensor.hvac_box_7_connection_state"
UNITS = ["climate.hvac_box_7_unit_a", "climate.hvac_box_7_unit_b"]
ZIGBEE_RESTART = "button.zigbee2mqtt_bridge_restart"
CLOCK: dict = {}


@pytest.fixture(autouse=True)
def _clock(freezer):
    freezer.move_to("2026-01-01T12:01:00+00:00")
    CLOCK["f"] = freezer


class Calls:
    def __init__(self, hass: HomeAssistant) -> None:
        self.selects, self.presses, self.notify, self.created, self.dismissed = [], [], [], [], []

        # Event-loop callbacks, not thread-pool jobs: a slow runner's first test did not wait for the
        # pool (issue #2), and async_set must run in the loop.
        @callback
        def select(call: ServiceCall) -> None:
            self.selects.append(dict(call.data))
            for e in call.data["entity_id"] if isinstance(call.data["entity_id"], list) else [call.data["entity_id"]]:
                hass.states.async_set(e, call.data["option"])
        hass.services.async_register("select", "select_option", select)
        hass.services.async_register("button", "press", callback(lambda c: self.presses.append(dict(c.data))))
        hass.services.async_register("notify", "phone", callback(lambda c: self.notify.append(dict(c.data))))
        hass.services.async_register("persistent_notification", "create", callback(lambda c: self.created.append(dict(c.data))))
        hass.services.async_register("persistent_notification", "dismiss", callback(lambda c: self.dismissed.append(dict(c.data))))
        hass.services.async_register("logbook", "log", callback(lambda c: None))

    def pressed(self) -> list[str]:
        out = []
        for p in self.presses:
            e = p["entity_id"]
            out += e if isinstance(e, list) else [e]
        return out


def _registry(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain="mqtt")
    entry.add_to_hass(hass)
    devs, ents = dr.async_get(hass), er.async_get(hass)
    bridge = devs.async_get_or_create(config_entry_id=entry.entry_id, identifiers={("mqtt", "hvac-box-7")}, name="HVAC Box 7")
    zigbee = devs.async_get_or_create(config_entry_id=entry.entry_id, identifiers={("mqtt", "zigbee2mqtt_bridge")}, name="Zigbee2MQTT")
    for entity_id, device in [(SAFE, bridge), (RESTART, bridge), (UPGRADE, bridge), (REASON, bridge), (UP, bridge), (CONN, bridge),
                              *[(u, bridge) for u in UNITS], (ZIGBEE_RESTART, zigbee)]:
        domain, obj = entity_id.split(".")
        ents.async_get_or_create(domain, "mqtt", obj, config_entry=entry, device_id=device.id, suggested_object_id=obj)
    CLOCK["device"] = bridge.id


async def _setup(hass: HomeAssistant, tmp_path: Path, *, conn: str | None = None, safe="Off", units="off", reason="Reboot", up_minutes_ago=60,
                 notify="notify.phone", crash=True) -> Calls:
    hass.config.config_dir = str(tmp_path)
    target = tmp_path / "blueprints/automation/david00769"
    target.mkdir(parents=True)
    shutil.copy(BLUEPRINT, target / BLUEPRINT.name)
    _registry(hass)
    hass.states.async_set(SAFE, safe)
    if conn is not None:
        hass.states.async_set(CONN, conn)
    hass.states.async_set(REASON, reason)
    hass.states.async_set(UP, (dt_util.utcnow() - timedelta(minutes=up_minutes_ago)).isoformat())
    for u in UNITS:
        hass.states.async_set(u, units)
    assert await async_setup_component(hass, "homeassistant", {})
    calls = Calls(hass)
    assert await async_setup_component(hass, "automation", {"automation": {"use_blueprint": {
        "path": f"david00769/{BLUEPRINT.name}",
        "input": {"bridge": CLOCK["device"], "notify_action": notify, "notify_on_crash": crash}}}})
    await hass.async_block_till_done()
    return calls


async def _advance(hass: HomeAssistant, minutes: int) -> None:
    """Move the frozen clock on a minute at a time, letting timers and runs complete.

    Waiting for Home Assistant to settle would hang on a run that waits for the bridge to come
    back, so each step gives the event loop a fixed number of turns instead. 20 was too few on
    GitHub's Linux runners (runs had not yet reached their actions); 500 is ample and fast."""
    for _ in range(minutes):
        CLOCK["f"].tick(timedelta(seconds=45))
        async_fire_time_changed(hass, fire_all=False)
        for _ in range(500):
            await asyncio.sleep(0)
        # The other 15 seconds of the minute: also lets a 10-second delay inside a run finish.
        CLOCK["f"].tick(timedelta(seconds=15))
        async_fire_time_changed(hass, fire_all=False)
        for _ in range(500):
            await asyncio.sleep(0)


async def test_safe_mode_is_turned_off_and_the_bridge_restarted(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path)
    hass.states.async_set(SAFE, "On")
    for u in UNITS:
        hass.states.async_set(u, "unknown")
    await _advance(hass, 9)
    assert calls.presses == []                          # not before the delay
    await _advance(hass, 3)
    assert [(s["entity_id"], s["option"]) for s in calls.selects] in ([(SAFE, "Off")], [([SAFE], "Off")])
    assert RESTART in calls.pressed()
    assert ZIGBEE_RESTART not in calls.pressed() and UPGRADE not in calls.pressed()


async def test_units_all_unknown_restarts_without_touching_safe_mode(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path)
    for u in UNITS:
        hass.states.async_set(u, "unknown")
    await _advance(hass, 12)
    assert RESTART in calls.pressed() and calls.selects == []


async def test_a_bridge_that_just_started_is_left_alone(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, up_minutes_ago=0)
    hass.states.async_set(UP, dt_util.utcnow().isoformat())
    for u in UNITS:
        hass.states.async_set(u, "unknown")
    await _advance(hass, 8)
    assert calls.presses == []


async def test_escalates_once_after_the_attempts(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path)
    for u in UNITS:
        hass.states.async_set(u, "unknown")
    await _advance(hass, 60)
    assert calls.pressed().count(RESTART) == 2          # at 10 and 20 minutes
    assert len(calls.created) == 1 and "power cycle" in calls.created[0]["title"]
    assert sum(1 for n in calls.notify if "power cycle" in n["title"]) == 1


async def test_units_flipping_between_unavailable_and_unknown_still_escalate(hass: HomeAssistant, tmp_path: Path) -> None:
    # A restarting bridge drops off MQTT (unavailable) and comes back with no state (unknown).
    calls = await _setup(hass, tmp_path)
    for u in UNITS:
        hass.states.async_set(u, "unknown")
    for minute in range(45):
        await _advance(hass, 1)
        if minute % 5 == 0:
            for u in UNITS:
                hass.states.async_set(u, "unavailable" if hass.states.get(u).state == "unknown" else "unknown")
    assert len(calls.created) == 1


async def test_a_crash_is_reported_even_when_the_bridge_recovers_by_itself(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path)
    hass.states.async_set(REASON, "Crash")
    await _advance(hass, 1)
    assert [n["title"] for n in calls.notify] == ["HVAC Box 7 crashed"]
    assert calls.presses == []                          # working units: nothing to recover


async def test_no_messages_when_turned_off_except_the_power_cycle(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, crash=False)
    hass.states.async_set(REASON, "Crash")
    for u in UNITS:
        hass.states.async_set(u, "unknown")
    await _advance(hass, 40)
    assert [n["title"] for n in calls.notify] == ["HVAC Box 7 needs a power cycle"]


async def test_restart_and_back_are_told_but_a_short_blip_is_not(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path)
    for u in UNITS:
        hass.states.async_set(u, "unknown")
    await _advance(hass, 3)
    for u in UNITS:
        hass.states.async_set(u, "off")
    await _advance(hass, 5)
    assert calls.notify == [] and calls.presses == []   # a blip: nothing at all
    for u in UNITS:
        hass.states.async_set(u, "unknown")
    await _advance(hass, 12)
    assert RESTART in calls.pressed()
    assert [n["title"] for n in calls.notify] == ["HVAC Box 7 is not working"]
    for u in UNITS:
        hass.states.async_set(u, "cool")
    await _advance(hass, 4)
    assert [n["title"] for n in calls.notify] == ["HVAC Box 7 is not working", "HVAC Box 7 is back"]
    assert calls.dismissed
    await _advance(hass, 40)
    assert calls.created == [] and calls.pressed().count(RESTART) == 1


async def test_a_missing_up_time_reading_means_no_restart(hass: HomeAssistant, tmp_path: Path) -> None:
    # A slow firmware upgrade: the bridge is off MQTT for longer than the alert delay.
    calls = await _setup(hass, tmp_path)
    hass.states.async_set(UP, "unavailable")
    for u in UNITS:
        hass.states.async_set(u, "unavailable")
    await _advance(hass, 25)
    assert calls.presses == []


async def test_power_cycled_into_safe_mode_after_the_escalation_is_recovered(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path)
    hass.states.async_set(SAFE, "On")
    for u in UNITS:
        hass.states.async_set(u, "unknown")
    await _advance(hass, 35)
    assert len(calls.created) == 1
    presses = calls.pressed().count(RESTART)
    # The owner power-cycles it: it starts again, still in safe mode (a saved setting).
    hass.states.async_set(REASON, "PowerOn")
    hass.states.async_set(UP, dt_util.utcnow().isoformat())
    hass.states.async_set(SAFE, "On")
    await _advance(hass, 8)
    assert calls.pressed().count(RESTART) == presses   # left alone while it boots
    await _advance(hass, 3)
    assert calls.pressed().count(RESTART) == presses + 1
    assert hass.states.get(SAFE).state == "Off"


async def test_a_crash_without_a_notify_action_leaves_a_notification(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, notify="")
    hass.states.async_set(REASON, "Crash")
    await _advance(hass, 1)
    assert [c["title"] for c in calls.created] == ["HVAC Box 7 crashed"]


async def test_a_bridge_that_keeps_returning_to_safe_mode_is_not_restarted_for_ever(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path)
    hass.states.async_set(SAFE, "On")
    for u in UNITS:
        hass.states.async_set(u, "unknown")
    await _advance(hass, 35)
    hass.states.async_set(REASON, "PowerOn")            # power-cycled, back in safe mode
    hass.states.async_set(UP, dt_util.utcnow().isoformat())
    hass.states.async_set(SAFE, "On")
    before = calls.pressed().count(RESTART)
    for i in range(3):                                  # after each restart it returns to safe mode
        await _advance(hass, 11)
        if i == 0:
            assert calls.pressed().count(RESTART) == before + 1   # the power-cycled boot is recovered
        if calls.pressed() and hass.states.get(SAFE).state == "Off":
            hass.states.async_set(REASON, "Reboot")
            hass.states.async_set(UP, dt_util.utcnow().isoformat())
            hass.states.async_set(SAFE, "On")
    presses = calls.pressed().count(RESTART)
    await _advance(hass, 60)
    assert calls.pressed().count(RESTART) == presses
    assert sum(1 for n in calls.notify if "keeps returning to safe mode" in n["title"]) == 1



# Online but off the air-conditioning bus (23 Dec 2026): the bridge was rewired, came up with
# safe mode off and its connection state `off`, and its units kept their last readings (36 C in
# a room at 25 C). Nothing read unknown, so the problem test above never fired. It is reported,
# without a restart, which cannot fix wiring.
async def test_off_the_bus_with_frozen_readings_is_reported_without_a_restart(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, units="cool")
    hass.states.async_set(CONN, "on")
    await _advance(hass, 1)
    hass.states.async_set(CONN, "off")
    await _advance(hass, 9)
    assert calls.notify == [] and calls.created == []
    await _advance(hass, 3)
    assert len(calls.created) == 1 and len(calls.notify) == 1
    assert "not connected to the air conditioners" in calls.notify[0]["message"]
    await _advance(hass, 40)
    assert calls.presses == [] and calls.selects == []      # no restart, no safe-mode change
    assert len(calls.notify) == 1                            # once
    hass.states.async_set(CONN, "on")
    await _advance(hass, 3)
    assert len(calls.notify) == 2 and "connected" in calls.notify[1]["title"].lower()
    assert len(calls.dismissed) >= 1


async def test_a_bridge_offline_to_mqtt_is_not_reported_as_off_the_bus(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, units="cool")
    hass.states.async_set(CONN, "unavailable")
    await _advance(hass, 15)
    assert not any("not connected to the air conditioners" in n.get("message", "") for n in calls.notify)


# A problem already there when the automation loads (probed 23 Dec 2026: safe mode at load, no
# restart in 90 minutes). The 5-minute sweep acts once on a problem the automation has not acted
# on: one recovery attempt and a push; the 10-minute ladder does not resume.
async def test_a_bridge_already_in_safe_mode_at_load_is_recovered_once(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, safe="On", units="unknown")
    await _advance(hass, 18)
    assert calls.pressed().count(RESTART) == 1
    assert any("before Home Assistant" in n["message"] for n in calls.notify)
    await _advance(hass, 90)
    assert calls.pressed().count(RESTART) == 1


async def test_off_the_bus_already_at_load_is_reported_once(hass: HomeAssistant, tmp_path: Path) -> None:
    calls = await _setup(hass, tmp_path, units="cool", conn="off")
    await _advance(hass, 20)
    msgs = [n for n in calls.notify if "not connected to the air conditioners" in n.get("message", "")]
    assert len(msgs) == 1
    assert calls.presses == []
    await _advance(hass, 60)
    assert len([n for n in calls.notify if "not connected" in n.get("message", "")]) == 1
