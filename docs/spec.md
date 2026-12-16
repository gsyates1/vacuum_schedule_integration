# Vacuum Schedule — Design Specification

Status: approved design, version 1. The integration and both cards are built; not yet tested in a live Home Assistant.

## 1. Scope

Vacuum Schedule is a Home Assistant custom integration with two Lovelace cards. It manages weekly cleaning schedules for robot vacuums and tells Home Assistant when to announce a run and when to run it.

The integration only decides **when** and **what**. It never controls the vacuum. It fires events, and the user's own automations and scripts carry out the announcement and the run. Those automations report back with an action, so failed runs are retried while the run window is still open.

One repository holds:

- the `vacuum_schedule` integration
- `vacuum-schedule-card`
- `vacuum-room-map-card`

The integration serves both cards' JavaScript and registers it with the frontend, so the integration and cards are installed and versioned together through HACS.

## 2. Integration

### 2.1 Config entry (one per vacuum)

| Field | Type | Rules |
|---|---|---|
| Vacuum | `vacuum` entity | Required. Only one config entry per vacuum. |
| Run Buffer | integer, minutes | Required, at least 5. Minimum gap between runs of this vacuum on the same day. |

### 2.2 Room map (per vacuum)

Each vacuum has its own room map, kept in the integration's storage. Each room has:

| Field | Type | Rules |
|---|---|---|
| Room Number | integer | Assigned by the integration when the room is added. It never changes and is never reused within that vacuum. |
| Room Name | string | Required, and unique within the vacuum (case-insensitive). Can be renamed at any time. |
| Segment | integer | Required. The vacuum's segment (room) ID. Different vacuums may use the same segment numbers. |

Schedule entries store the room number, so renaming a room never affects existing entries.

Room numbers appear in the room map card, in the sensor's schedule attributes and in event data. They let automations identify a room without depending on its name. The schedule card and its dialog work only with room names.

A room can't be deleted while any schedule entry for that vacuum uses it.

### 2.3 Schedule entry

**Stored fields:**

| Field | Type | Rules |
|---|---|---|
| Schedule ID | string | A GUID assigned by the integration. |
| Enabled | boolean | |
| Day of Week | `sun` … `sat` | |
| Run Time | time | |
| Run Window | integer, minutes | Default 60, at least 1. The window must end the same day it starts. |
| Announce Offset | integer, minutes | Default 0. 0 means no announcement. |
| Announcement | string | Free text for the announcement. |
| Room | room number | Must exist in this vacuum's room map. |
| Clean Mode | `Vac` / `Mop` / `Vac+Mop` | |
| Vac Frequency | integer, weeks | Default 1, at least 1. Used when Clean Mode is `Vac` or `Vac+Mop`. |
| Mop Frequency | integer, weeks | Default 1, at least 1. Used when Clean Mode is `Mop` or `Vac+Mop`. |
| Last Run | datetime or null | Set by `has_run`. |
| Last Vacuumed | datetime or null | Set by `has_run` when the run included vacuuming. |
| Last Mopped | datetime or null | Set by `has_run` when the run included mopping. |
| Last Announced | datetime or null | Set by `has_announced`. |

**Computed every tick (never stored):**

| Field | How it's worked out |
|---|---|
| Run Window Start | The next occurrence of Day of Week at Run Time whose window hasn't ended, which hasn't already run (Last Run is earlier than its start), and whose Effective Clean Mode isn't a skip (see 2.4). Once a run is recorded, the next run moves straight to the following occurrence. |
| Run Window End | Run Window Start + Run Window. |
| Announce Window Start | Run Window Start − Announce Offset. Not set if Announce Offset is 0. |
| Announce Window End | Run Window Start. |
| Effective Clean Mode | The mode for the run at Run Window Start (see 2.4). |
| Active | Enabled, now is within the run window, and Last Run is earlier than Run Window Start. |
| Announce | Enabled, Announce Offset > 0, now is within the announce window, and Last Announced is earlier than Announce Window Start. |

All times are local and handle DST changes.

If an entry is edited after it has already run today and its new window falls later that same day, it runs again. This is intended.

### 2.4 Vac and mop frequency

For an occurrence of the entry starting at time *S*:

- **Vacuuming is due** if Last Vacuumed is empty, or at least `7 × Vac Frequency` calendar days separate the date of Last Vacuumed and the date of *S*.
- **Mopping is due** if Last Mopped is empty, or at least `7 × Mop Frequency` calendar days separate the date of Last Mopped and the date of *S*.
- A clean earlier on the same day as *S* doesn't block it. This only happens when an entry that already ran is moved later the same day, and it then runs again.

The Effective Clean Mode for that occurrence:

| Clean Mode | Vacuuming due | Mopping due | Effective Clean Mode |
|---|---|---|---|
| `Vac` | yes | — | `Vac` |
| `Vac` | no | — | skip |
| `Mop` | — | yes | `Mop` |
| `Mop` | — | no | skip |
| `Vac+Mop` | yes | yes | `Vac+Mop` |
| `Vac+Mop` | yes | no | `Vac` |
| `Vac+Mop` | no | yes | `Mop` |
| `Vac+Mop` | no | no | skip |

A skipped occurrence has no announcement and no run. Run Window Start moves forward to the next occurrence that isn't a skip.

`has_run` sets Last Vacuumed if the Effective Clean Mode it records includes vacuuming. It sets Last Mopped if that mode includes mopping.

With both frequencies at 1, every occurrence runs with the configured Clean Mode.

### 2.5 Validation

- Two entries for the same vacuum on the same Day of Week are rejected if `[start, end + Run Buffer)` overlaps `[start′, end′ + Run Buffer)`. This applies whatever their frequencies are.
- Room must exist in the vacuum's room map. Room names must be unique within the vacuum.
- Field rules in 2.1–2.3 are enforced on add and update.
- Failures raise `ServiceValidationError` with a readable message.

### 2.6 Entity

One sensor per config entry, named **`<vacuum name> Schedule`**.

- **State:** the earliest Run Window Start across the enabled entries (device class `timestamp`), or `unknown` if none are enabled.
- **Attributes:**
  - `vacuum_entity`
  - `count`: number of schedule entries
  - `next_entry_id`: the Schedule ID behind the state
  - `schedules`: every entry with its stored and computed fields, including `room_number` and `room_name`
- `schedules` is excluded from the recorder.

### 2.7 Tick and events

The integration has its own timer that fires once a minute at second 0. On each tick it works out every entry's computed fields and then fires:

| Event | Fired |
|---|---|
| `vacuum_schedule_announce` | every tick while the entry's Announce is true |
| `vacuum_schedule_run` | every tick while the entry's Active is true |

Both events carry the same data:

| Key | Value |
|---|---|
| `vacuum_entity` | the vacuum's entity ID |
| `schedule_entity` | the schedule sensor's entity ID |
| `schedule_id` | the entry's Schedule ID |
| `room_number` | the entry's room number |
| `room_name` | the room's current name |
| `segment` | the room's segment ID |
| `effective_clean_mode` | `Vac`, `Mop` or `Vac+Mop` |
| `announcement` | the entry's announcement text |
| `announce_offset` | minutes |
| `run_window_start` | ISO datetime |
| `run_window_end` | ISO datetime |

The events keep firing until the handler calls `has_announced` or `has_run`. That gives retry within the window: for example, a handler that skips a run because nobody is home will get the event again next minute.

### 2.8 Actions

Every action targets one schedule sensor. Every action raises `ServiceValidationError` on failure.

Responses are objects, as Home Assistant requires; datetimes are ISO strings.

**Schedule actions:**

| Action | Parameters | Returns |
|---|---|---|
| `add_schedule` | entry fields, with `room_name` instead of a room number | the new entry |
| `update_schedule` | `schedule_id`, the fields to change (`room_name` if the room changes) | the updated entry |
| `delete_schedule` | `schedule_id` | — |
| `has_run` | `schedule_id` | `last_run`, `last_vacuumed`, `last_mopped` |
| `has_announced` | `schedule_id` | `last_announced` |

**Room actions:**

| Action | Parameters | Returns |
|---|---|---|
| `get_room_names` | — | `{room_names: [...]}`, sorted |
| `get_rooms` | — | `{rooms: [{room_number, room_name, segment}]}` |
| `add_room` | `room_name`, `segment` | the new room |
| `update_room` | `room_number`, `room_name` and/or `segment` | the updated room |
| `delete_room` | `room_number` | — (refused if a schedule entry uses the room) |

## 3. Cards

Both cards:

- Are plain custom elements in one file, `frontend/vacuum-schedule-cards.js`, with no dependencies. The integration serves it and loads it on every dashboard, so no dashboard resource needs adding. Dialogs use the browser's native `<dialog>` and form controls, styled with theme variables.
- Appear in the dashboard's card picker and have a visual editor for their entity.
- Are styled to match Mushroom cards: they use the theme and Mushroom CSS variables, rounded tiles, and the same icon and text styling. They fall back to theme defaults when Mushroom isn't installed.
- Work in the sections layout. With **Rows on "auto"** the card grows to fit its rows. With **a fixed row count** set on the layout tab, the card fills exactly that height, the header row stays fixed, and the rows scroll beneath it.
- Show errors returned by the integration in the dialog that caused them.

### 3.1 `vacuum-schedule-card`

**Config:** `entity`, the vacuum's schedule sensor.

**Table:** no title. Column headers **Enabled · Room · Next Run**, with a `+` button at the right end of the header row. Rows are sorted by Day of Week (Sunday first), then by Run Time.

- **Enabled column**
  - A switch icon like the Mushroom toggle: green when on, grey when off.
  - Tapping it calls `update_schedule` straight away, with no dialog.
- **Room column:** the room name.
- **Next Run column**
  - Format: `<day> <M/D h:mm AM/PM> <clean mode> announce at: <h:mm AM/PM>`
  - Example: `Sun 12/14 8:30 PM Vac+Mop announce at: 8:15 PM`
  - `<day>` is the configured Day of Week. The date and time are Run Window Start, `<clean mode>` is the Effective Clean Mode, and the announce time is Announce Window Start.
  - Colours:

    | Part | Colour |
    |---|---|
    | day | primary text colour, bold |
    | date and time | primary text colour |
    | clean mode | cyan |
    | `announce at:` | secondary (light grey) text colour |
    | announce time | primary text colour |

  - If Announce Offset is 0, the `announce at: …` part is left off.
  - The text wraps when it doesn't fit.
  - On a disabled row the next run is still shown, dimmed.

**Dialog**

- Tapping a row (anywhere except the Enabled cell) opens the edit dialog. The `+` button opens the same dialog empty.
- Fields:
  - Enabled
  - Day of Week
  - Run Time
  - Run Window
  - Announce Offset
  - Announcement
  - Room: a drop-down filled from `get_room_names`
  - Clean Mode
  - Vac Frequency: shown only for `Vac` and `Vac+Mop`
  - Mop Frequency: shown only for `Mop` and `Vac+Mop`
- Delete (with a confirmation) is in the edit dialog.

### 3.2 `vacuum-room-map-card`

**Config:** none needed. A vacuum drop-down at the top lists every `vacuum_schedule` sensor, found through the entity registry by platform.

**Table:** columns **Room Number · Room Name · Segment**, with a `+` button in the header row. Rows are sorted by Room Number.

**Dialog:**

- Add asks for Room Name and Segment. Edit can change Room Name and Segment; Room Number is shown but can't be changed.
- Delete (with a confirmation) is in the edit dialog. If a schedule uses the room, the integration's error is shown and the room is not deleted.

## 4. Intended use

The integration expects two user automations per installation, each handling events for every vacuum.

**Both handlers:**

- `mode: single` with `max_exceeded: silent`. Events keep arriving every minute, and the handler may still be running.
- Check any conditions of their own first (for example, that someone is home). If a check fails, they simply stop; the next event retries.

**Run handler** (`vacuum_schedule_run`), in this order:

1. Start the clean, using `vacuum_entity`, `segment` and `effective_clean_mode`.
2. Call `has_run`.
3. Do any bookkeeping.

`has_run` comes straight after the step that does the real work. A failure before it means the run is retried. A failure in bookkeeping after it doesn't re-send the vacuum.

**Announce handler** (`vacuum_schedule_announce`):

1. Make the announcement.
2. Call `has_announced`.

Call scripts directly (not via `script.turn_on`) so the handler waits for them to finish. `mode: single` then covers the whole run.

Other automations can look ahead using the sensor's state (the next run start) and the `schedules` attribute. For example, an automation could prepare a room shortly before its run by matching on `room_number`.
