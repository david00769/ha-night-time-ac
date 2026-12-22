# Night time AC

This is a Home Assistant blueprint that keeps a room at or below a temperature limit
overnight, and keeps the room's air conditioner switched off, and therefore quiet, for
the rest of the time.

[![Open your Home Assistant instance and show the blueprint import dialog with this blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/create-link/?redirect=blueprint_import&blueprint_url=https%3A%2F%2Fgithub.com%2Fdavid00769%2Fha-night-time-ac%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fdavid00769%2Fnight_time_ac.yaml)

This repository also has a second blueprint, [Keep a GSSSmartAC air-conditioning bridge
connected](#keep-a-gssmartac-air-conditioning-bridge-connected), for anyone whose air
conditioners reach Home Assistant through a GSSSmartAC bridge.

## Contents

- [What it does](#what-it-does)
- [Why it exists](#why-it-exists)
- [What you need](#what-you-need)
- [Installation and setup](#installation-and-setup)
- [The inputs, one by one](#the-inputs-one-by-one)
- [How it behaves](#how-it-behaves)
- [Probing a room that has no temperature reading](#probing-a-room-that-has-no-temperature-reading)
- [Sharing a unit with other automations](#sharing-a-unit-with-other-automations)
- [Dashboard example](#dashboard-example)
- [Lessons learned on real hardware](#lessons-learned-on-real-hardware)
- [Troubleshooting](#troubleshooting)
- [Limitations](#limitations)
- [Keep a GSSSmartAC air-conditioning bridge connected](#keep-a-gssmartac-air-conditioning-bridge-connected)
- [Warn about an air-conditioning mode conflict](#warn-about-an-air-conditioning-mode-conflict)
- [Changes between versions](#changes-between-versions)
- [Development and tests](#development-and-tests)
- [License](#license)

## What it does

You choose a temperature limit and the hours of the night during which the blueprint
should act. For each room that you switch on, it then does the following.

1. If the room has stayed above your limit (plus a small margin) for a few minutes, and
   its windows are closed, it turns the air conditioner on in cool mode.
2. When the room is back at the limit, or the unit has stopped cooling, or the night
   ends, it switches the unit off and puts back the temperature setting the unit had
   before.
3. It then waits for a while before it will start the unit again, so that the unit does
   not keep switching on and off.

The blueprint only ever cools, and never heats. It only takes over a unit that is
switched off. It hands the unit back to you as soon as you change it yourself.

## Why it exists

The blueprint was written for a bedroom served by a ducted Toshiba air conditioner. It
is an SMMS-i VRF system, which means one outdoor unit serves several rooms. Even after
the room reaches the temperature the unit is set to, such a unit keeps its fan running,
and you can hear the refrigerant moving. Someone in the household did not like the
noise and turned the air conditioner off at night. The room then warmed up, whoever was
too hot woke up and turned it back on, and the noise started again.

What was wanted was neither "on all night" nor "off all night". It was "off and quiet
until the room is actually too hot, then cool it, then switch off again". A simple
schedule cannot do that, and neither can the unit's own thermostat, because the
thermostat keeps the fan running while it waits.

## What you need

- Home Assistant 2024.10.0 or later.
- A `climate` entity for the air conditioner, and the unit must offer the `cool` mode. A
  unit that does not offer `cool` is never started.
- Preferably a temperature sensor placed in the room itself. Without one, the room can
  only be started by probing, which is described later.
- Optionally, contact sensors (binary sensors that are on while open) for the windows
  and doors.
- A handful of helpers, which are small entities that Home Assistant stores for you. A
  blueprint cannot remember anything by itself, so these hold the settings you share
  between rooms and the automation's own notes. The section that follows explains how to
  create them.

## Installation and setup

Setup has four steps: create the helpers, import the blueprint, create one automation
for each room, and optionally add a dashboard card.

### 1. Create the helpers

Each room needs three helpers of its own, and all the rooms share four more. A fifth
shared helper is optional.

You can create the helpers in either of two ways.

**As a package of YAML files.**

1. In `configuration.yaml`, add the following so that Home Assistant reads packages:
   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```
2. Copy [`examples/night_time_ac_helpers.yaml`](examples/night_time_ac_helpers.yaml) into
   the `/config/packages/` folder. It defines the shared helpers and the three helpers
   for one room called Bedroom. For each further room, repeat its three per-room helpers
   with a different room name.
3. Restart Home Assistant.

**In the user interface.** Go to Settings, then Devices & services, then Helpers, then
Create helper, and create the following.

| Helper | Type in the interface | Settings |
| --- | --- | --- |
| Night time AC | Toggle | Shared master switch. |
| Night time AC limit | Number | Shared. Minimum 18, maximum 28, step 0.5, unit °C. For Fahrenheit, use 64, 82, 1 and °F. |
| Night time AC start and Night time AC end | Date and/or time | Shared. Choose **time** only, not date. |
| Night time AC last action (optional) | Text | Shared. Maximum length 255. |
| Night time AC - Bedroom | Toggle | This room's own on and off switch. |
| Night time AC - Bedroom owned | Toggle | Used only by the automation. Leave it alone. |
| Night time AC - Bedroom state | Text | Used only by the automation. The **maximum length must be 255**. |

A newly created helper starts at its minimum value. The limit therefore starts at 18 °C,
and the start and end times both start at 00:00, which means "no hours" and nothing
runs. Set the limit and the hours before you expect anything to happen, for example
22 °C with hours from 21:00 to 07:00.

### 2. Import the blueprint

Use the import button at the top of this page. Alternatively, in Home Assistant go to
Settings, then Automations & scenes, then Blueprints, choose Import blueprint, and paste
this address:

`https://github.com/david00769/ha-night-time-ac/blob/main/blueprints/automation/david00769/night_time_ac.yaml`

### 3. Create one automation for each room

Go to Create automation and choose Night time AC. Then pick the room's air conditioner,
a temperature sensor in the room, the window contacts and the helpers. The next section
explains every input.

If several rooms share one outdoor unit (a multi-split or VRF system), give each room a
different value for **Second of each minute to check**, so that the rooms do not all try
to start at the same instant. Use 0, 20 and 40 for three rooms, or 0, 12, 24, 36 and 48
for five.

### 4. Add a dashboard card (optional)

[`examples/dashboard_card.yaml`](examples/dashboard_card.yaml) is an example card. See
the [dashboard example](#dashboard-example) below.

## The inputs, one by one

The names below are the ones the automation editor shows. The blueprint's own
descriptions in the editor say the same things in fewer words.

**Room section**

| Input | Required | What it is |
| --- | --- | --- |
| Air conditioner | Yes | A `climate` entity that offers `cool`. |
| Room temperature sensor | Needed in order to start normally | A sensor with the temperature device class, placed in the room. If you leave it empty, the room can only start through probing. |
| Windows and doors | No | Binary sensors that are on while open. The room only starts once all of them have been closed for a while, and a running unit is switched off when one stays open. |

**Helpers section**

| Input | Required | What it is |
| --- | --- | --- |
| This room's switch | Yes | A toggle that turns the automation on or off for this room. |
| This room's owned flag | Yes | A toggle used only by this automation. It is on while the automation is running the unit. |
| This room's state store | Yes | A text helper used only by this automation, with a maximum length of 255. It holds the automation's notes, such as the setting to put back. |
| Master switch | Yes | A toggle shared by every room. |
| Temperature limit | Yes | A number helper shared by every room, in the temperature unit that Home Assistant uses. |
| Start time and End time | Yes | Two date and/or time helpers, set to hold a time only, shared by every room. If they are equal, the automation never runs. If the end is earlier than the start, the hours run past midnight. |

**Tuning and integration section**

| Input | Default | What it does |
| --- | --- | --- |
| Margin above the limit before starting | 0.5 | How far above the limit the room must be before the unit starts. It is in the limit's unit and cannot be below 0.2. For Fahrenheit, use 1. |
| Minutes over the limit before starting | 5 | How long the room must stay over the limit plus the margin before the unit starts. |
| Minutes off before starting again | 15 | How long to wait after switching the unit off before starting it again. |
| Minutes idle before switching a running unit off | 10 | How long a unit that this automation started may sit without cooling before it is switched off. Set 0 to keep it on until the room reaches the limit or the night ends. |
| Probe a room with no reading every (minutes) | 0 (off) | The shortest time between two probes of a room that has no temperature reading. |
| Probe length (minutes) | 3 | How long the fan runs during a probe before the unit's reading is trusted. |
| Probe fan speed | low | The fan speed used during a probe. |
| Minutes a window stays open before a running unit stops | 2 | How long a window must stay open before a running unit is switched off. |
| Minutes every window must be closed before starting | 5 | How long every window must have been closed before the unit may start. |
| Second of each minute to check | 0 | The second of each minute at which the room is checked. |
| Leave alone while | Empty | Entities that must all be off before this room may start. An entity that is unavailable or unknown counts as not off. |
| Last action text | Empty | An optional text helper that receives a short note when the automation starts a unit, returns it to off, hands it back to a person, or starts a probe because the room was too hot. The end of an ordinary probe is recorded in the logbook only. |
| Battery level sensor and Grid power sensor | Empty | Optional sensors whose values are only added to the log message and the last action text. They never influence a decision. |

## How it behaves

### When it checks

The automation checks the room once a minute, at the second you choose. It also checks
immediately whenever the master switch, the room's own switch or the temperature limit
changes. Only one run happens at a time, and a check that arrives while another is still
running is silently skipped. Because of the once-a-minute rhythm, starts and stops can
lag by up to about a minute.

### Whether it acts at all

Before it does anything, the automation confirms that all of its helpers have loaded:
the master switch, the owned flag and the room's switch must be on or off, the limit
must be a number, the start and end must be times, and the state store must exist and
allow at least 255 characters. If any of these is not true, it does nothing. This
matters after a restart, because a helper that is off cannot otherwise be told apart
from one that has not loaded yet.

It acts on a room only when the master switch is on, the room's own switch is on, and
the time of day is inside your hours. If the start time is later than the end time, the
hours run past midnight. If they are equal, there are no hours.

### Starting the unit

The automation starts a unit only when all of the following are true.

- The unit is currently off. A unit that is already on, in any mode and at any setting,
  is left alone completely, because someone else switched it on.
- The unit offers the `cool` mode.
- Every entity in *Leave alone while* is off.
- Every window and door has been closed for at least the closed time. A contact sensor
  that is unavailable, or that has been removed, counts as not closed.
- The cooldown since the last time the automation switched the unit off has passed.
- A room temperature reading exists, and it is at or above the limit plus the margin.
- That has stayed true for the hold time, which is five minutes by default. If the room
  cools below the threshold before then, the timer is forgotten and starts again later.

When all this is true, the automation first saves what it will need to put back. It then
turns on the owned flag, switches the unit to `cool`, and sets the temperature. The
temperature it sends is your limit, rounded down to the unit's own step (for example
half a degree or a whole degree) and kept within the unit's allowed range. Rounding down
means the unit is never asked to stop short of the limit, and rounding to the unit's own
step means the unit reports back exactly what it was sent, so nothing needs to be sent
again during the night. A unit that does not report a step is treated as having half a
degree, or whole degrees when the limit is in Fahrenheit. The automation then writes a
note in the logbook, and in the last action text if you gave one.

The automation checks that the unit really switched to cool at the setting it was sent.
If it did not, the commands are sent again after two minutes.

### Stopping the unit

For a unit that it started, the automation stops it, meaning it switches it off, when
any of the following happens.

- The room has come back to the limit or below it.
- The hours end, or the master switch or the room's own switch is turned off.
- A window or door has stayed open for the open time, which is two minutes by default.
- The unit has stopped cooling for the idle time, which is ten minutes by default. Many
  units keep their fan running once they reach their setpoint, which is the noise this
  blueprint is meant to avoid. A unit counts as not cooling when it reports an action of
  idle or fan, or, for units that never report that, when its own temperature reading is
  at or below its setpoint. If the room is still warm afterwards, the unit is started
  again after the cooldown and the hold time.

On a hot night this can mean several short runs instead of one long one. Each run is at
least as long as the idle time, and each gap is at least as long as the cooldown plus
the hold time. By default that is about 10 minutes on and 20 minutes off.

After the unit is confirmed off, the automation puts back the temperature setting the
unit had before it was started. The setting is restored after switching off, and not
before, because a setting sent just before off was lost on a real unit, whereas one sent
to a unit that was already off arrived within seconds and left the unit off. The
automation then clears its notes, switches off the owned flag and starts the cooldown.

If the room sensor goes offline while the unit is running, the unit carries on until one
of the other stop conditions applies. If the unit itself becomes unavailable, the
automation keeps its notes and retries based on what the unit reports once it returns.

### When you change the limit

If you change the limit while a unit started by the automation is running, the
automation sends the new rounded target to that unit. A unit that someone else turned
on is not affected.

### When a person takes over

The automation judges what the unit reports, not what it last sent, and it gives every
change some time before concluding that a person made it. Readings can lag behind
commands, and an integration can report a unit as unavailable for a minute, so a missing
reading never counts as a change. Once the unit has been confirmed cooling, the
following count as a person's change, and the automation hands the unit back.

| What changed | How long it must last |
| --- | --- |
| The setpoint, or the fan speed | 90 seconds, counted from when the automation first saw the difference |
| The mode, to anything other than cool or off | 60 seconds |
| The unit being off | 3 minutes |

Handing a unit back means the automation switches off the owned flag, stops managing the
unit, and leaves that room alone until the night ends or the room's own switch is turned
off. It does not undo or touch anything the person did. While a change is being judged,
the automation does nothing else, so it cannot undo the person's change by accident.
Setpoints are compared within half of the unit's step, because units round the values
they are given.

If the master switch is turned off, a unit that is already running is still switched off
and put back, but a room that was handed back stays released until the night ends or its
own switch is turned off.

## Probing a room that has no temperature reading

This part is optional and is off by default.

If a room has no room temperature sensor, or its sensor is offline, the blueprint can
probe the room. To probe, it runs the unit's fan for a few minutes and then reads the
unit's own temperature sensor. An idle unit measures the air inside itself, but once air
is moving through it, its reading follows the room.

- **When it happens.** Only during your hours, only when nothing else would stop a
  normal start, and no more often than the number of minutes you set in *Probe a room
  with no reading every*. The unit must offer both the `cool` and `fan_only` modes.
- **What happens first.** The automation switches the unit to fan only, and nothing else
  at first. Once the unit reports that it is running, the automation notes the unit's
  fan setting and turns the fan down to the probe speed, which is `low` by default. It
  then waits for the probe length.
- **If the room is too hot.** If the reading is at or above the limit plus the margin,
  the automation goes straight on to cooling. The fan stays at the quiet speed, and it
  is put back to its earlier setting while the unit is still running, before the unit
  is switched off.
- **If the room is fine.** Otherwise the automation puts the fan back while the unit is
  still running, confirms that it landed, and switches the unit off.
- **If someone interrupts.** A person who switches the unit to another mode takes it
  over as usual, with the fan still at the probe speed. A person who switches it off
  (an off reading has to last two minutes to count) causes the room to be left alone
  until the next night. In that case the fan is left at the probe speed, because
  setting the fan on a unit that is off can switch it back on.
- **Commands that do not land.** The automation sends them again. A probe that never
  starts is sent off after five minutes. A fan setting that will not go back is given
  three minutes. If cooling is not confirmed within five minutes, the probe winds down
  to off. When in doubt, the probe ends with the unit off.
- **The night ending, or a window staying open.** Either ends the probe early.

On the ducted unit this was developed on, running on low fan, the unit's reading was
about 1 °C away from the room until about 150 seconds had passed, and then matched. The
default probe length is therefore three minutes, and the reading is used only at the
end, because an idle unit can read either too high or too low. Each probe is a few
minutes of fan noise, so probing is off by default. A temperature sensor in the room is
better, and probing is the fallback.

## Sharing a unit with other automations

If something else may also run the same air conditioner, for example a routine that uses
spare solar power, put that routine's "I am running this unit" flag in *Leave alone
while*. The Night time AC automation then will not start the unit while that flag is on,
or while the flag has not loaded yet. It also never stops a unit that it did not start,
and never touches a unit that is already on.

## Dashboard example

[`examples/dashboard_card.yaml`](examples/dashboard_card.yaml) is a card made of three
parts. A tile shows and toggles the master switch. A list shows the limit, the start and
end times, and one switch for each room. Underneath, a line of text says what each room
is doing now, using one of these words: probing, cooling, left alone tonight, off, or
watching. It then shows the last action text. The entity ids in the example match the
helpers file, so change them if you named your helpers differently.

## Lessons learned on real hardware

These are the reasons behind several design decisions, so that they are not undone by
accident.

- **Use a sensor in the room, not the air conditioner's own reading.** An idle ducted
  unit measures the air inside itself. One unit read about 14 °C overnight while the
  room was at 20 to 22 °C, and another read 1 °C above its room. Both matched the room
  within a few minutes of the fan starting. The room sensor therefore decides when to
  start and stop, and the unit's own reading is used only while air is moving.
- **Put the setpoint back after switching off, and put the fan back before.** A setpoint
  sent just before off was lost, but one sent to an off unit landed within seconds. The
  fan is the other way round, because a fan setting sent to an off unit may switch it
  back on. The automation does both in the safe order and checks that each landed.
- **Judge a manual change by what the unit reports, and give it time.** Readings lag
  behind commands and can drop out for a minute, so a change only counts once it has
  lasted, and a missing reading never counts as one.
- **Keep "the automation started this" in its own helper.** If the state store is wiped,
  or a write to it fails, a unit the automation started must still be switched off
  rather than left cooling all night. That is why each room has an owned flag as well as
  the state store.

## Troubleshooting

**The automation never does anything.** Open the automation, choose Traces, and look at
the most recent trace. If the first condition failed, one of the helpers is missing, has
not loaded yet, or the state store's maximum length is below 255. The default of 100 is
too short.

**The room never starts.** Check each of these in turn.
- The master switch and the room's switch are on.
- The time is inside your hours. If the start and end times are both 00:00, there are no
  hours.
- The unit is off. A unit that is already on is never taken over.
- The room temperature is at least the limit plus the margin, and has been for the full
  hold time.
- Every window has been closed for the closed time, and none is unavailable.
- Every entity in *Leave alone while* is off.
- The unit offers the `cool` mode.
- The cooldown after the last stop has passed.
- A room temperature sensor is selected. Without one, nothing happens unless probing is
  on.

**The unit was switched off and the automation now ignores the room.** A person, or
another system, changed the unit while the automation was running it, so the automation
handed it back. The room stays left alone until the night ends or the room's own switch
is turned off and on. The logbook says "changed by someone".

**The unit switches on and off repeatedly, for example every half hour.** This is the idle stop working as
designed, when the unit's own thermostat is satisfied before the room sensor reaches the
limit. To reduce it, lengthen *Minutes off before starting again*, raise the margin, or set
*Minutes idle before switching a running unit off* to 0, which keeps the unit running
(fan included) until the room reaches the limit.

**Several rooms start at the same moment and the outdoor unit struggles.** Give each
room a different *Second of each minute to check*.

**The setpoint is wrong after the unit switches off.** Check that the unit reports its
setting accurately. Integrations that only assume a state (see Limitations) cannot be
checked.

## Limitations

- Each automation manages one `climate` entity. A zoned ducted system that exposes one
  entity for several rooms needs one automation and one room sensor.
- **Integrations that cannot see the unit.** Integrations that send infrared commands
  (such as SmartIR or Broadlink) only assume what state the unit is in, so a person
  using the remote control is never noticed. Some cloud integrations switch a unit on
  when they are sent a setpoint, which can briefly restart the unit as its earlier
  setting is put back. Test a full cycle with your integration before relying on it.
- The room is checked once a minute, so starts and stops lag by about a minute.
- If the unit's own thermostat is satisfied before the room sensor reaches the limit,
  the idle stop switches the unit off, and it starts again if the room stays over the
  limit. On a hot night this can mean a few short runs instead of one long one.
- After a power cut or a crash, Home Assistant restores helpers to the values it last
  saved, which is every 15 minutes and at shutdown. A unit that was started in the few
  minutes before the cut can come back looking as though a person had started it, and be
  left running. A clean restart does not have this problem.
- If an integration reports a unit as `off` for three minutes during a fault, and the
  unit then comes back cooling, the automation has already handed it back, and it is
  left running.
- A room that has been handed back is freed when the night ends or when its own switch
  goes off, but not when the master switch goes off.
- If a person changes the fan during a probe, or during the three minutes in which the
  fan is being put back, the automation puts it back again.
- After a restart, a room sensor that has not reported yet counts as having no reading,
  so a room may be probed once.
- If *Minutes idle before switching a running unit off* is 0, a room that was cooled
  after a probe has no room reading to stop on, so it cools until the night ends. Keep
  the idle stop switched on if you use probing.
- Blueprints have no version number. Re-importing a blueprint replaces the file under
  every automation that uses it, so read the changelog first.

## Keep a GSSSmartAC air-conditioning bridge connected

[![Open your Home Assistant instance and show the blueprint import dialog with this blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/create-link/?redirect=blueprint_import&blueprint_url=https%3A%2F%2Fgithub.com%2Fdavid00769%2Fha-night-time-ac%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fdavid00769%2Fgssmartac_bridge_watchdog.yaml)

A GSSSmartAC bridge is a small ESP32 module that connects a ducted or VRF air-conditioning
system (Toshiba, Daikin, Mitsubishi and others) to Home Assistant over MQTT. Night time AC,
and anything else that controls those air conditioners, depends on it. This blueprint keeps
it working.

### Why it exists

After a crash the bridge can restart in **safe mode**. It then stays connected to MQTT, so
it looks online, but it stops talking to the air conditioners: every one of them reads
`unknown` and nothing can control them. Safe mode is a saved setting, so switching the
bridge off and on again does not clear it. On the installation this blueprint was written
for, that lasted five days before anyone noticed. Turning safe mode off and restarting the
bridge from Home Assistant fixed it in a minute.

### What it does

- **A crash:** when the bridge reports one (its *Reset reason* sensor turns to `Crash`),
  you are told at once, even if it then recovers by itself.
- **A problem:** safe mode is on, or none of the bridge's air conditioners has a state
  (`unknown` or `unavailable`). Nothing happens until it has lasted for the alert delay,
  long enough for a firmware upgrade to reboot the bridge.
- **Recovery:** then, and every 10 minutes while the problem lasts, up to the number of
  attempts you choose, it turns safe mode off and presses the bridge's Restart button. It
  never restarts a bridge that started less than 9 minutes ago. You are told when the first
  restart happens, and told again when the bridge is back.
- **A power cycle:** if the problem outlasts the attempts, a persistent notification (and a
  message, if you set a notify action) asks you to switch the bridge off and on. It clears
  by itself when the bridge is working again.
- **After a power cycle, a crash or a firmware upgrade:** whenever the bridge starts up in
  safe mode (which a power cycle does not clear), safe mode is turned off and the bridge
  restarted 9 minutes later, even after the power-cycle message. If it goes back into safe
  mode after the blueprint's own restart (its reset reason reads `Reboot`), the blueprint
  stops restarting it and tells you it keeps returning to safe mode.
- **While it reboots:** if the bridge's up-time reading is missing, it is treated as just
  started and is not restarted, so a slow firmware upgrade is left to finish.

It needs no helpers. It never presses the bridge's Upgrade button and never changes an air
conditioner.

### Finding the bridge's controls

You choose only the bridge's device. The blueprint finds the bridge's *Safe Mode* select,
*Restart* button, *Reset reason* and *Up time* sensors and its air conditioners among that
device's entities, by the end of their entity ids (`_safemode`, `_restart`,
`_reset_reason`, `_up_time`, and the `climate.` domain). So it keeps working when a
firmware upgrade renames the bridge. One upgrade renamed it from `Toshiba-AC` to
`gssmartac-dad8`, along with every MQTT topic. It looks only on the bridge's own device,
because other MQTT devices have Restart buttons too; Zigbee2MQTT, for one, has
`button.zigbee2mqtt_bridge_restart`.

### The inputs

- **GSSSmartAC bridge:** the bridge's device, as MQTT discovery created it.
- **Act after (minutes):** how long a problem must last before the blueprint acts. The
  default is 10.
- **Software recovery attempts:** how many 10-minute restart rounds to try before asking
  for a power cycle. The default is 2, so you are asked after 30 minutes.
- **Notify action:** optional, for example `notify.mobile_app_your_phone`, or a script that
  takes `title` and `message`. Without one you get only the persistent notification.
- **Tell me about every crash and restart:** on by default. Turn it off to be messaged only
  when you have to power-cycle the bridge. Without a notify action, a crash leaves a
  persistent notification instead.

### Limitations

- If Home Assistant restarts during a problem, the timers start again from when it is back.
- If the bridge is still broken 24 hours after the first restart, you are not told when it
  is later back.
- It cannot fix a bridge that has lost power or Wi-Fi; that is what the power-cycle message
  is for.
- After the power-cycle message it stops its timed restarts; it acts again only when the
  bridge starts up in safe mode for a reason other than its own restart, or when the problem
  clears and returns. A bridge with no reset-reason sensor is not restarted after a boot.
- A bridge that crashes after every restart is restarted about every 10 minutes, and each
  crash is reported (if *Tell me about every crash and restart* is on). Its crash loop is the
  thing to fix; the messages say so.
- It presses the first `button.*_restart` on the bridge's device; current firmware has only
  one.

## Warn about an air-conditioning mode conflict

[![Open your Home Assistant instance and show the blueprint import dialog with this blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/create-link/?redirect=blueprint_import&blueprint_url=https%3A%2F%2Fgithub.com%2Fdavid00769%2Fha-night-time-ac%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fdavid00769%2Fac_mode_conflict.yaml)

Indoor units on a heat-pump VRF or multi-head system share one outdoor unit, and the outdoor
unit can only heat or cool at a time. If one unit is set to heat while others cool, one side
stands by, usually with nothing more than a small icon on its wall controller. This blueprint
tells you when that happens. It only reads the units and never changes one.

### Why it exists

On one installation, on a 37 C afternoon, a single living-room controller was set to heat by
mistake. Every other unit stalled for three hours before anyone worked out why; the
air-conditioning bridge was unplugged in the meantime on suspicion of causing it.

### What it does

- **Conflict:** when at least one chosen unit is on heat and at least one is on cool or dry
  for the delay, it creates a persistent notification and, if you give one, sends a message.
  The message names the odd one out (the side with fewer units, the heating side on a tie)
  and the units it conflicts with, for example *"Living Room AC is on heat while Great Room
  AC, Dining Room AC are on cool."*
- **Resolved:** once no unit has conflicted for a minute, the notification clears and you are
  told.

Units that are off, on auto (heat/cool), on fan only, or unavailable do not count.

### The inputs

- **Air conditioners on one outdoor unit:** the indoor units that share an outdoor unit. Make
  one automation per outdoor unit if you have several.
- **Warn after (minutes):** how long a conflict must last before you are told, so that
  changing modes one room at a time does not set it off. The default is 5.
- **Notify action:** optional, for example `notify.mobile_app_your_phone`, or a script that
  takes `title` and `message`. Without one you get only the persistent notification.

### Limitations

- A heat-recovery system can heat and cool at once; it does not need this blueprint.
- A unit on auto (heat/cool) is not counted, because Home Assistant does not say which way it
  is running.
- If Home Assistant restarts during a conflict, the run ends and the notification clears; a
  conflict that is still there is reported again after the delay.

## Changes between versions

[`CHANGELOG.md`](CHANGELOG.md) lists every change, and marks any change that needs you to
edit your automations.

## Development and tests

The tests need [uv](https://docs.astral.sh/uv/). Run them from the repository folder
with:

```sh
uv run --group dev pytest
```

The tests load the blueprint file itself and render its templates against a small
stand-in for Home Assistant's template functions. The stand-in is not Home Assistant, so
every release is also checked on a real Home Assistant instance.

The GSSSmartAC bridge blueprint is tested inside a real Home Assistant instead: the tests in
`ha_tests/` load it as an automation against a fake bridge, with time frozen. Run them with:

```sh
uv run --isolated --no-project --python 3.13 --with homeassistant \
  --with pytest-homeassistant-custom-component --with pytest-timeout \
  pytest -p pytest_homeassistant_custom_component -p no:cacheprovider \
  --asyncio-mode=auto --timeout=120 ha_tests
``` The same tests run on
GitHub for every push and pull request, using `.github/workflows/tests.yml`.

## License

This project is released under the [MIT license](LICENSE). Copyright (c) 2026
david00769.
