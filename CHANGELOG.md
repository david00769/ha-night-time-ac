# Changelog

Re-importing the blueprint replaces it under every automation that uses it, so
any change to inputs or behaviour is listed here, and a change that needs you to
edit your automations is marked **Breaking**. Releases are git tags.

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
