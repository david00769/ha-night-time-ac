# Changelog

Re-importing the blueprint replaces it under every automation that uses it, so
any change to inputs or behaviour is listed here, and a change that needs you to
edit your automations is marked **Breaking**. Releases are git tags, made only on a commit whose
GitHub run is green; 1.3.0 and 1.4.0 were never tagged, and the v1.4.1 release carries them.

## 1.6.0 (unreleased)

No automation needs to be edited. If 1.5.0 is never tagged, the 1.6.0 release carries it.

- **Tests:** the Night time AC blueprint now runs as a real automation in Home Assistant
  (issue #3).
- **New, off by default:** *Ignore a room reading older than (minutes)*. A sensor that stopped
  reporting then no longer starts the unit on its last value. Left at 0, nothing changes
  (issue #4).
- **New, off by default:** *Notify action for an open window*. One message a night when a room
  is over the limit and only an open window keeps the unit from starting. Left empty, nothing
  changes.
- **Fixed, very long fan mode names:** after a probe, if the unit ignored the command to put
  the fan back and the time of that command did not fit in the state store, the command was
  sent every minute for good and the unit was never switched off. The fan is now left as it
  is and the unit switched off (issue #4).

- **New, off by default:** *Carry on after a person's change until*. Until that time, a change
  made by hand no longer ends the night for the room: a unit switched off can start again, and
  a changed setpoint or fan speed is kept. Left empty, nothing changes.
- **New, off by default:** *Dry mode counts as cooling*. A unit the automation started that is
  in dry mode stays in its care.
- **Fixed, a start in the wrong mode:** some units ignore the mode sent with a start and come
  on in the mode they were last in. That was taken for a person's change, and the room was left
  alone all night. Cool is now sent again, at most twice, before that conclusion.

## 1.5.0 (2026-12-24)

No automation needs to be edited.

- **Mode conflict, new optional inputs:** *Units another automation may own* and *Their owned
  flags*, in the same order. Auto-resolve turns off a listed unit whose flag is on, instead of
  switching it to the other mode. Without them, nothing changes. Before, auto-resolve could set
  a bedroom that Night time AC was cooling to heat; Night time AC then let go of it, and it
  heated all night (issue #1).
- **Tests:** the Home Assistant test environment is pinned (`requirements-ha-tests.txt`), and
  the fake services run in the event loop. The GitHub run was red from 22 Dec until this
  (issue #2).

## 1.4.1 (2026-12-24)

No automation needs to be edited.

- **Mode conflict, fixed:** with no conflict, every 5-minute sweep logged `UndefinedError: ...
  no element 0` (Home Assistant renders the variables before the conditions, and the list of
  odd units is then empty). Alerts and auto-resolve were not affected. A test now checks that
  a sweep with no conflict logs no error.

## 1.4.0 (2026-12-23)

No automation needs to be edited.

- **Mode conflict, new opt-in auto-resolve:** *Auto-resolve after (minutes, 0 = never)*, *Tie
  temperature* and *Connection sensor* are new inputs. With the default 0 the blueprint
  behaves as in 1.3.0 and still only reads the units. When set, a conflict that lasts that
  long is cleared by switching the units on the losing side (the side with fewer units) to
  the mode of the rest; on a tie, cool wins when the rooms average at least the tie
  temperature. It changes only the mode, tells you what it did, and tells you if the switch
  did not take. While the connection sensor is not `on`, it waits.
- **Mode conflict, *Connection sensor* is an entity picker** (binary sensors only), not a
  text box, so it can be chosen from a list. It was introduced a few hours earlier on the
  same day as a text input; an empty value still means no sensor.
- **Bridge watchdog, new "online but off the air-conditioning bus" alert:** when the bridge's
  connection state is `off` while its units keep their last readings, for the alert delay,
  you get one notification and no restart, and a message when the connection is back. It
  needs the bridge's `*_connection_state` sensor; a bridge without one never raises it.
- **Both blueprints, a 5-minute sweep for problems already there at load.** Their template
  triggers fire only on a change from false to true, so a conflict, a bridge in safe mode or
  a bridge off the bus that was already there when Home Assistant started (or the automation
  was saved) was never acted on; the watchdog left such a bridge alone for good. Now a sweep
  every 5 minutes acts on a problem that has lasted the delay plus a minute when the
  automation has not run since it began. For the watchdog that is one recovery attempt and a
  message, not the full ladder.
- README: both blueprints now document every input, the entities the watchdog looks for and
  what another bridge would need, how to supply your own "is it live" signal, the messages
  each sends, worked examples and limits.

## 1.3.0 (2026-12-22)

- **New blueprint, *Warn about an air-conditioning mode conflict*:** tells you when one air
  conditioner is on heat while another on the same outdoor unit is on cool or dry, and again
  when it is resolved. It only reads the units. Night time AC and the bridge watchdog are
  unchanged.

## 1.2.0 (2026-12-17)

- **New blueprint, *Keep a GSSSmartAC air-conditioning bridge connected*:** tells you when the
  bridge crashes, recovers it from safe mode by itself (safe mode off, then a restart), and
  asks you to power-cycle it only when that fails. Night time AC itself is unchanged.
- Night time AC documentation only; there is no change in behaviour, and no automation needs to be
  edited. The README has been rewritten as a complete guide in full sentences, with a
  contents list, an explanation of every input, a description of how the night and day
  logic behaves, and a troubleshooting section. The blueprint's description and the
  description of every input have been rewritten so that each can be understood without
  the README, and the explanatory comments in the blueprint, the example files and the
  tests have been rewritten in full sentences. No input was added, removed or renamed,
  and no default, selector, trigger, condition, action or template logic was changed.

## 1.1.0 (2026-11-13)

- **Probing (new, off by default):** a room with no room reading can be probed: run the
  fan for a few minutes, read the unit's own sensor, and cool if it is over. New inputs:
  *Probe a room with no reading every (minutes)*, *Probe length (minutes)*, *Probe fan
  speed*. Existing automations are unchanged until you set *Probe every*.
- The fan is put back while the unit is still running, before it switches off.
- Clearer input descriptions; the margin shows its unit; README reorganised, with a UI
  helper table.

## 1.0.0 (2026-11-12)

First release. Tested on a Toshiba VRF bedroom unit: start on a
room sensor, cool to the limit, switch off when the room is back at the limit or
the unit has stopped cooling, restore the setpoint after off, hand a unit back on
any manual change after it has held (90 seconds for setpoint or fan, a minute for
another mode, three minutes for off). Setpoints are rounded to the unit's step and
compared within half of it.
