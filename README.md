# Night time AC

This is a Home Assistant blueprint that keeps a room at or below a temperature limit
overnight, and keeps the room's air conditioner switched off, and therefore quiet, for
the rest of the time.

[![Open your Home Assistant instance and show the blueprint import dialog with this blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/create-link/?redirect=blueprint_import&blueprint_url=https%3A%2F%2Fgithub.com%2Fdavid00769%2Fha-night-time-ac%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fdavid00769%2Fnight_time_ac.yaml)

This repository also has two more blueprints: [Keep a GSSSmartAC air-conditioning bridge
connected](#keep-a-gssmartac-air-conditioning-bridge-connected), for anyone whose air
conditioners reach Home Assistant through a GSSSmartAC bridge, and [Warn about an
air-conditioning mode conflict](#warn-about-an-air-conditioning-mode-conflict), for any
heat-pump system where several indoor units share one outdoor unit.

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
| Ignore a room reading older than (minutes) | 0 (off) | A reading the sensor has not reported again for this long counts as no reading: it cannot start the unit, and the room is probed instead if probing is on. A unit already running carries on as with a lost sensor: until the idle stop or the end of the hours. |
| Second of each minute to check | 0 | The second of each minute at which the room is checked. |
| Carry on after a person's change until | Empty (off) | From the start time until this time, a person's change does not end the night for the room; see "When a person takes over". Enter 00:00:00 for midnight. |
| Dry mode counts as cooling | Off | A unit this automation started that is in dry mode stays in its care: stopped at the limit, and able to start again. The automation itself still only asks for cool. |
| Leave alone while | Empty | Entities that must all be off before this room may start. An entity that is unavailable or unknown counts as not off. |
| Notify action for an open window | Empty | A notify action (for example `notify.mobile_app_your_phone`) or a script that takes `title` and `message`. It is called when the room has been over the limit for the hold time and only an open window keeps the unit from starting; the message names the window. At most once a night, except that a probe forgets it, so a room whose sensor drops out may be told twice. It needs a room temperature reading: a room that is only probed is never told. |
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
| The mode, to anything other than cool or off (or dry, if *Dry mode counts as cooling* is on) | 60 seconds |
| The unit being off | 3 minutes |

Handing a unit back means the automation switches off the owned flag, stops managing the
unit, and leaves that room alone until the night ends or the room's own switch is turned
off. It does not undo or touch anything the person did. While a change is being judged,
the automation does nothing else, so it cannot undo the person's change by accident.
Setpoints are compared within half of the unit's step, because units round the values
they are given.

**Carrying on until a chosen time.** With *Carry on after a person's change until* set, for
example to midnight, a change made between the start time and that time is treated like this:

- **Switched off:** wound up like an ordinary stop. The room may start again after *Minutes
  off before starting again* if it is over the limit, so somebody who wants the unit to stay
  off uses the room's own switch.
- **Setpoint or fan speed:** the person's setting is kept, and the unit is still switched off
  at the limit. Changing the limit replaces the kept setpoint.
- **Another mode, such as heat:** the unit is left running for the person, and the automation
  does not stop it. The room can start again once the unit is off.

From that time on, a change hands the unit back until the next night, as described above.

**A start that comes on in the wrong mode.** Some units ignore the mode sent with a start and
come on in the mode they were last in, which may even be heat. If a unit has not yet been
confirmed cooling and shows another mode for a minute, the automation sends cool again, at
most twice. After that it takes the mode as a person's choice.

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
is turned off and on. The logbook says "changed by someone". To keep the night going until
a certain time, set *Carry on after a person's change until*.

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
- **Very long fan mode names** (more than about 20 characters each) can make the notes about a
  probed room longer than the state store holds. Home Assistant then does not save them and
  logs `Invalid value`. With names of about 40 characters the unit was still switched off in
  tests, but the room may be left alone until the next night, as if a person had changed it.
  With names of about 60 characters or more the unit can be left cooling, so do not use
  probing with names that long.
- A room sensor that stops reporting keeps showing its last value. Unless *Ignore a room
  reading older than* is set (it is off by default), that value is still believed. If you
  set it, choose a number longer than the sensor's quietest spell: some report only when the
  value changes.
- Blueprints have no version number. Re-importing a blueprint replaces the file under
  every automation that uses it, so read the changelog first.

## Keep a GSSSmartAC air-conditioning bridge connected

[![Open your Home Assistant instance and show the blueprint import dialog with this blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/create-link/?redirect=blueprint_import&blueprint_url=https%3A%2F%2Fgithub.com%2Fdavid00769%2Fha-night-time-ac%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fdavid00769%2Fgssmartac_bridge_watchdog.yaml)

A GSSSmartAC bridge is a small ESP32 module that connects a ducted or VRF air-conditioning
system (Toshiba, Daikin, Mitsubishi and others) to Home Assistant over MQTT. Night time AC,
and anything else that controls those air conditioners, depends on it. This blueprint keeps
it working.

This blueprint is written for that one bridge and its firmware. It is not a general
"restart anything that stops working" watchdog. [What another bridge would
need](#what-another-bridge-would-need) says how far it can be reused.

### Why it exists

After a crash the bridge can restart in **safe mode**. It then stays connected to MQTT, so
it looks online, but it stops talking to the air conditioners: every one of them reads
`unknown` and nothing can control them. Safe mode is a saved setting, so switching the
bridge off and on again does not clear it. On the installation this blueprint was written
for, that lasted five days before anyone noticed. Turning safe mode off and restarting the
bridge from Home Assistant fixed it in a minute.

A second failure looked different. After the air-conditioning wiring was changed, the bridge
stayed online and out of safe mode, but lost its connection to the indoor-unit bus. Home
Assistant kept showing every unit's last reading, with nothing to say they were frozen. That
is what the *off the bus* alert below is for.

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
- **Online but off the air-conditioning bus (new in 1.4.0):** the bridge's *Connection
  state* sensor is `off`, while at least one air conditioner still has a reading (not
  `unknown` or `unavailable`), and this has lasted for the alert delay. The bridge is then
  reachable but not talking to the units, and the readings are the last ones it saw. You get
  a persistent notification and, if you set a notify action, a message. **It does not
  restart the bridge**, because a restart cannot fix wiring. When the connection state has
  been `on` for 2 minutes, the notification clears and you are told. It does not fire when
  the connection state is `unavailable` (the bridge is offline to MQTT, which the problem
  test above covers) or when every unit is `unknown` (the same).

It needs no helpers. It never presses the bridge's Upgrade button and never changes an air
conditioner.

### Finding the bridge's controls

You choose only the bridge's device. The blueprint finds everything else among that
device's entities, by the end of the entity id. This is the whole contract:

| What it needs | Entity id it looks for, on the bridge's device | Used for | If missing |
| --- | --- | --- | --- |
| Safe Mode select | `select.*_safemode`; its state is `On` or `Off` | the safe-mode problem; turning safe mode off | safe mode is never seen or changed; the "no unit has a state" problem still works |
| Restart button | `button.*_restart` (the first one) | restarting the bridge | it never restarts the bridge |
| Reset reason sensor | `sensor.*_reset_reason`; `Crash` and `Reboot` are the values it reads | crash message; telling its own restart from other starts | no crash message; a start in safe mode is not restarted; you are told it keeps returning to safe mode |
| Up time sensor | `sensor.*_up_time`; its state is the start time (a timestamp) | never restarting a bridge that started under 9 minutes ago; the boot-in-safe-mode trigger | the bridge counts as started long ago; the boot-in-safe-mode trigger never fires |
| Connection state | `binary_sensor.*_connection_state`; `on` while it talks to the units | the off-the-bus alert and its all-clear | that alert never fires |
| Air conditioners | any `climate.` entity on the device | "none of the units has a state" | the problem test looks only at safe mode |

Because it matches the end of the id, it keeps working when a firmware upgrade renames the
bridge. One upgrade renamed it from `Toshiba-AC` to `gssmartac-dad8`, along with every MQTT
topic. It looks only on the bridge's own device, because other MQTT devices have Restart
buttons too; Zigbee2MQTT, for one, has `button.zigbee2mqtt_bridge_restart`.

### What another bridge would need

The matching is on purpose, and it is the only part tied to this bridge, so a different
bridge can use the blueprint if its device offers entities that end the same way and mean the
same thing:

- the device must be an MQTT (or other) device that Home Assistant has registered, with its
  entities attached to it;
- for the core recovery (safe mode off, restart): a `select` ending `_safemode` with
  options `On` and `Off`, and a `button` ending `_restart`;
- for the "not talking to the units" test: `climate` entities on the same device;
- for the rest: the reset-reason, up-time and connection-state entities in the table above.

Anything missing only switches off the feature that needs it, as the table shows. The
blueprint does not let you pick each entity separately. That would be five more inputs for a
blueprint whose logic (safe mode, the 9-minute rule, `Crash` and `Reboot`) is specific to
this firmware. If your bridge needs different entities, copy the blueprint and change the
`select(...)` patterns; they are written out in full in the file, once per trigger.

### The inputs

- **GSSSmartAC bridge:** the bridge's device, as MQTT discovery created it. The picker lists
  only MQTT devices. Change it only if you have more than one bridge (make one automation
  for each).
- **Act after (minutes):** how long a problem must last before the blueprint acts, from 5 to
  60. The default is 10, long enough for a firmware upgrade to reboot the bridge. Lower it
  if you would rather act sooner and your bridge never takes that long to start. This
  delay also applies to the off-the-bus alert.
- **Software recovery attempts:** how many 10-minute restart rounds to try before asking
  for a power cycle, from 1 to 6. The default is 2, so with the default delay you are asked
  after 30 minutes (10 + 2 x 10).
- **Notify action:** optional, for example `notify.mobile_app_your_phone`, or a script that
  takes `title` and `message`. Without one you get persistent notifications only, and the
  "is not working" and "is back" messages are not sent at all.
- **Tell me about every crash and restart:** on by default. Turn it off to be messaged only
  when you have to power-cycle the bridge or when it is off the bus. Without a notify
  action, a crash leaves a persistent notification instead.

### Notifications it sends

| When | Where | Clears |
| --- | --- | --- |
| The bridge reports a crash | notify action, else a persistent notification (only if *Tell me about every crash and restart* is on) | stays until dismissed |
| First restart attempt | notify action (needs the setting above); then a second message when it is back | n/a |
| Needs a power cycle | persistent notification and notify action | when the bridge is working again, 2 minutes after |
| Keeps returning to safe mode | persistent notification and notify action | stays until dismissed |
| Online but off the air-conditioning bus | persistent notification and notify action | when the connection is back for 2 minutes |

### Examples

- *The bridge crashes and recovers.* You get "crashed" at once. Nothing else happens.
- *The bridge sits in safe mode after a crash.* After 10 minutes: safe mode is turned off, the
  bridge restarts, and you get "is not working" and, once it works, "is back".
- *It is still broken after 30 minutes.* You get "needs a power cycle". You switch it off and
  on; if it starts in safe mode, 9 minutes later safe mode is turned off and it restarts.
- *The wiring is wrong.* The connection state goes `off` and the units keep their last
  readings. After 10 minutes you are told, once, and nothing is restarted.

### Limitations

- **A problem already there when the automation loads.** The timers are template triggers,
  which fire only when their test changes from false to true. A problem that was already there
  when Home Assistant started, or when the automation was saved, is never seen by them (tested:
  a bridge in safe mode at load was left alone for 90 minutes). A sweep every 5 minutes covers
  this: once the problem has lasted the alert delay plus a minute, and the automation has not
  run since it began, it makes **one** recovery attempt (safe mode off, restart) and tells you,
  or sends the off-the-bus alert. The 10-minute ladder of further attempts and the power-cycle
  message do not resume: you are asked to power-cycle the bridge yourself if it is not back.
  A plain reload of unchanged automations does not lose the timers; Home Assistant only
  reloads automations whose settings changed.
- The waits for "it is back", and for the off-the-bus all-clear, end if Home Assistant
  restarts. The off-the-bus notification then stays until you dismiss it.
- If the bridge is still broken 24 hours after the first restart, you are not told when it
  is later back. The same 24-hour limit applies to the off-the-bus all-clear.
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
- The off-the-bus alert needs the `*_connection_state` sensor. A bridge that is off the bus
  and also has every unit `unknown` is handled as the first kind of problem (restart), not
  this one.

## Warn about an air-conditioning mode conflict

[![Open your Home Assistant instance and show the blueprint import dialog with this blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/create-link/?redirect=blueprint_import&blueprint_url=https%3A%2F%2Fgithub.com%2Fdavid00769%2Fha-night-time-ac%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fdavid00769%2Fac_mode_conflict.yaml)

Indoor units on a heat-pump VRF or multi-head system share one outdoor unit, and the outdoor
unit can only heat or cool at a time. If one unit is set to heat while others cool, one side
stands by, usually with nothing more than a small icon on its wall controller. This blueprint
tells you when that happens. By default it only reads the units and never changes one. Since
1.4.0 it can also fix the conflict by itself, if you ask it to.

It works with any `climate` entities. It is not tied to one make of air conditioner or to
one bridge.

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
- **Auto-resolve (new in 1.4.0, off by default):** if the conflict is still there
  *Auto-resolve after (minutes)* after it began, it sets the units on the losing side to the
  mode of the rest. Then it tells you what it switched, and tells you if the switch did not
  take within 5 minutes.

Units that are off, on auto (heat/cool), on fan only, or unavailable do not count.

#### How auto-resolve decides

The winning side is the one with more units. The units on the other side are the ones
switched.

- 2 on cool, 1 on heat: the heating unit is set to cool.
- 1 on cool, 2 on heat: the cooling unit is set to heat.
- A tie (for example one on heat and one on cool): it averages the `current_temperature` of
  the units that are on heat, cool or dry. If the average is at least *Tie temperature*, cool
  wins; otherwise heat wins. If no unit reports a temperature, it changes nothing and you are
  not told it did.
- Units on `dry` count as the cool side. A `dry` unit on the losing side is set to `heat`; a
  unit on `heat` on the losing side is set to `cool`.

It changes only a unit's mode (`climate.set_hvac_mode`). It never changes a temperature,
turns a unit on, or touches a unit that is not part of the conflict. The one unit it turns
off is one another automation is running (next section). It decides from
the states at that moment, not from those when the conflict began, so if someone has fixed
it in the meantime it does nothing.

#### With Night time AC (new in 1.5.0)

Night time AC starts a bedroom in cool, even when other units are on heat in the evening, and
that makes a conflict by itself. If auto-resolve then set that bedroom to heat, Night time AC
would read it as a person's choice and let go of it: the room would heat at its night setpoint
all night, with no automation in charge (issue #1).

List those units in *Units another automation may own*, and in *Their owned flags* each one's
owned flag (Night time AC's *This room's owned flag*), in the same order. When auto-resolve
would switch a listed unit while its flag is on, it turns that unit off instead and says so.
The rest of the losing side is switched as usual.

To avoid the conflict in the first place, you can also give Night time AC a template binary
sensor that is `on` while any other unit is heating, in its *Leave alone while*: the bedroom
then does not start until the heating stops.

#### Using your own "is it live?" signal

Home Assistant shows the last state it received. If the thing that reports your air
conditioners' modes has stopped (a bridge off its bus, an offline gateway), those modes may
be stale, and switching units on stale information could make things worse. The
*Connection sensor* input is how you say "only act when the states are live".

Choose any binary sensor that is `on` while the units' states can be trusted:

- a bridge's connection-state sensor (for a GSSSmartAC bridge, `binary_sensor.*_connection_state`);
- a ping or "device tracker" binary sensor for the gateway;
- a template binary sensor of your own, for example one that is `on` when the units' last
  update is under 5 minutes old:

  ```yaml
  template:
    - binary_sensor:
        - name: "AC readings are live"
          state: >-
            {{ (now() - states.climate.living_room.last_updated).total_seconds() < 300 }}
  ```

  This particular test is only a sketch. Air conditioners that do not change often will look
  stale, so use it only if your units report regularly.

While the sensor is not `on`, auto-resolve waits and sends one message saying so. It then
waits, with no time limit, until the sensor is `on`, looks again at the units, and switches
them only if the conflict is still there. If you choose no sensor, auto-resolve always acts
when its delay is up. Without auto-resolve, this input does nothing.

### The inputs

- **Air conditioners on one outdoor unit:** the indoor units that share an outdoor unit
  (any `climate` entities). Make one automation per outdoor unit if you have several, and
  choose only units on the same outdoor unit.
- **Warn after (minutes):** how long a conflict must last before you are told, so that
  changing modes one room at a time does not set it off. From 1 to 60; the default is 5.
- **Auto-resolve after (minutes, 0 = never):** how long after the conflict began (counted
  from when it began, so this includes the warning delay) before the odd units are switched.
  From 0 to 120. The default 0 turns it off. It only works if it is larger than the warning
  delay; a value equal to or below the warning delay (5 or less with the default) is the same
  as 0, and nothing is switched. A good value is 15 to 30, long enough for a person to fix it first.
- **Tie temperature:** only used on a tie. If the rooms' average temperature is at or above
  this, cool wins; below it, heat wins. From 10 to 35, default 22. The rooms
  are averaged in whatever unit their climate entities report, with no conversion, and the
  input only accepts 10 to 35, so it suits Celsius. With Fahrenheit units a tie is decided
  badly (every room is above 35); leave auto-resolve off, or avoid ties, in that case.
- **Connection sensor (optional):** a binary sensor that is `on` while the units' states are
  live. See above. Empty by default. It is an entity picker, so you can only pick a binary
  sensor.
- **Notify action:** optional, for example `notify.mobile_app_your_phone`, or a script that
  takes `title` and `message`. Without one you get only the persistent notification.

### Notifications it sends

| When | Persistent notification | Notify action |
| --- | --- | --- |
| Conflict has lasted the warning delay | created (id is stable for the chosen units) | sent |
| Auto-resolve is waiting for the connection sensor | no | sent, once |
| Auto-resolve switched units | the notification is updated | sent |
| The switch did not take in 5 minutes | no | sent |
| No unit conflicts any more | dismissed | "resolved" |

### Examples

- *Three rooms, one left on heat, auto-resolve off.* After 5 minutes you are told which room
  is the odd one. Nothing is changed. You press the wall controller.
- *Same, auto-resolve after 20 minutes, with a connection sensor.* After 5 minutes you are
  told, and are told that it will be switched at 20. If nobody has fixed it at 20 minutes and
  the sensor is `on`, the heating room is set to cool and you are told.
- *Two rooms, one on heat, one on cool, 29 C average, tie temperature 22.* Cool wins, so the
  heating room is switched to cool.

### Limitations

- A heat-recovery system can heat and cool at once; it does not need this blueprint.
- A unit on auto (heat/cool) is not counted, because Home Assistant does not say which way it
  is running.
- **A conflict already there when the automation loads.** The main trigger is a template
  trigger, which fires only when its test changes from false to true, so a conflict that was
  already there when Home Assistant started or the automation was saved is not seen by it
  (tested: no alert in 60 minutes). A sweep every 5 minutes covers this: once the conflict has
  lasted the warning delay plus a minute, and the automation has not run since it began, it is
  reported, and auto-resolved if that is on, exactly as a new conflict. So after a restart you
  hear about a conflict that is still there within the delay plus up to 6 minutes.
- If Home Assistant restarts during a conflict, the run ends (and with it a pending
  auto-resolve); the sweep then starts it again as above. You may get the warning twice for
  one conflict that spans a restart.
- It runs once at a time (one conflict for the chosen units), and a second conflict that
  starts while the first run is still waiting is not reported separately.
- Auto-resolve cannot tell why a unit is on a mode. A person who sets a unit to heat on
  purpose will have it switched back if the other units outnumber it.
- If the unit does not accept the mode (some units refuse a mode while another controller
  holds the outdoor unit), you are told that the switch did not take, once.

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

All three blueprints are also tested inside a real Home Assistant: the tests in `ha_tests/`
load each as an automation against fake units, with time frozen. The versions are pinned in `requirements-ha-tests.txt` (Home Assistant 2026.2.3 with
its test plugin). Run them with:

```sh
uv run --isolated --no-project --python 3.13 --with-requirements requirements-ha-tests.txt \
  pytest -p pytest_homeassistant_custom_component -p no:cacheprovider \
  --asyncio-mode=auto --timeout=120 ha_tests
```

A release is tagged only on a commit whose GitHub run is green.

The same tests run on
GitHub for every push and pull request, using `.github/workflows/tests.yml`.

## License

This project is released under the [MIT license](LICENSE). Copyright (c) 2026
david00769.
