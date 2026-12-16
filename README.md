# Vacuum Schedule

Weekly cleaning schedules for robot vacuums in Home Assistant.

Set up each vacuum's rooms once, then build a list of weekly runs: which room, on which day and at what time, whether to vacuum, mop or both, and how often. Vacuum Schedule tells you when a run is due and when to announce it ahead of time. Your own automations decide how to announce it and how to start the vacuum, so it works with any vacuum and any announcement method.

Included:

- **Vacuum Schedule integration**: keeps the schedules and room lists, and fires events when an announcement or a run is due.
- **Vacuum Schedule card**: view, add, edit, delete and enable/disable a vacuum's runs.
- **Vacuum Room Map card**: manage each vacuum's rooms.

## Installation

1. In HACS, open the menu and choose **Custom repositories**.
2. Add `https://github.com/gsyates1/vacuum_schedule_integration` with the type **Integration**.
3. Install **Vacuum Schedule** and restart Home Assistant.
4. Go to **Settings → Devices & services → Add integration** and choose **Vacuum Schedule**.
5. Pick a vacuum and set its **Run Buffer**: the minimum number of minutes between two runs on the same day.
6. Repeat step 4 for each vacuum.

The cards are installed with the integration. You don't need to add any dashboard resources.

Each vacuum gets a sensor named **`<vacuum name> Schedule`**. Its state is the start of the vacuum's next run.

## Setting up rooms

Add a **Vacuum Room Map** card (`type: custom:vacuum-room-map-card`) to any dashboard, pick a vacuum at the top, and add its rooms. Optionally set `entity` to the schedule sensor of the vacuum it should show first.


- **Room Name**: any name you like. You can rename a room later without affecting its schedules.
- **Segment**: the room's ID on the vacuum's map. This is the number your vacuum's integration uses to clean a single room.

The **Room Number** is assigned for you. Automations can use it to identify a room even after it's been renamed.

A room can't be deleted while a schedule uses it.

## Scheduling runs

Add a **Vacuum Schedule** card and choose the vacuum's schedule sensor. In YAML:

```yaml
type: custom:vacuum-schedule-card
entity: sensor.my_vacuum_schedule
```

In a sections dashboard the card grows to fit its rows. To give it a fixed height instead, set **Rows** on the card's layout tab; the rows then scroll inside the card.

The table lists one row per run, Sunday first:

- **Enabled**: tap the switch to turn the run on or off.
- **Room**: the room to clean.
- **Next Run**: the day, the date and time of the next run, what it will do (Vac, Mop or Vac+Mop), and when it will be announced. For example: `Sun 12/14 8:30 PM Vac+Mop announce at: 8:15 PM`.

Tap **+** to add a run, or tap a row to edit or delete it. Each run has:

| Setting | Meaning |
|---|---|
| Enabled | Whether this run is active. |
| Day of Week | The day the run happens. |
| Run Time | When the run should start. |
| Run Window | How many minutes after the Run Time the run may still start, for example if nobody was home at first. |
| Announce Offset | How many minutes before the run to announce it. 0 means no announcement. |
| Announcement | The text to announce. |
| Room | The room to clean. |
| Clean Mode | Vac, Mop or Vac+Mop. |
| Vac Frequency | Vacuum every N weeks. |
| Mop Frequency | Mop every N weeks. |

How the frequencies work: a Vac+Mop run with Vac Frequency 1 and Mop Frequency 2 vacuums every week and also mops every other week. A run with nothing due that week is skipped, and the card shows the next week the run will happen.

Two runs for the same vacuum on the same day can't overlap, including the vacuum's Run Buffer.

## Automations

Vacuum Schedule doesn't start the vacuum itself. It fires events every minute while something is due, until your automation reports that it's done.

### Events

| Event | Fired while |
|---|---|
| `vacuum_schedule_announce` | an announcement is due and hasn't been reported done |
| `vacuum_schedule_run` | a run is due and hasn't been reported done |

Event data:

| Key | Description |
|---|---|
| `vacuum_entity` | The vacuum. |
| `schedule_entity` | The vacuum's schedule sensor. |
| `schedule_id` | The run's ID. Pass it back to `has_run` / `has_announced`. |
| `room_number` | The room's number. |
| `room_name` | The room's name. |
| `segment` | The room's segment ID on the vacuum. |
| `effective_clean_mode` | What to do this time: `Vac`, `Mop` or `Vac+Mop`. |
| `announcement` | The announcement text. |
| `announce_offset` | Minutes between the announcement and the run. |
| `run_window_start` | When the run is due. |
| `run_window_end` | When the run window closes. |

### Reporting back

- After starting the vacuum, call `vacuum_schedule.has_run`.
- After making the announcement, call `vacuum_schedule.has_announced`.

Until you do, the event fires again every minute until its window closes. If your automation decides not to act (for example, nobody is home), it can simply stop, and it will get another chance next minute.

### Example run automation

```yaml
alias: Vacuum schedule run
mode: single
max_exceeded: silent
triggers:
  - trigger: event
    event_type: vacuum_schedule_run
conditions:
  - condition: state
    entity_id: input_boolean.someone_home   # your own presence check
    state: "on"
actions:
  - action: vacuum.send_command
    target:
      entity_id: "{{ trigger.event.data.vacuum_entity }}"
    data:
      command: app_segment_clean
      params:
        - segments: ["{{ trigger.event.data.segment }}"]
          repeat: 1
  - action: vacuum_schedule.has_run
    target:
      entity_id: "{{ trigger.event.data.schedule_entity }}"
    data:
      schedule_id: "{{ trigger.event.data.schedule_id }}"
```

The `app_segment_clean` command shown is for Roborock vacuums. Use whatever your vacuum's integration needs, and set the vacuum/mop mode from `effective_clean_mode` first.

### Example announce automation

```yaml
alias: Vacuum schedule announce
mode: single
max_exceeded: silent
triggers:
  - trigger: event
    event_type: vacuum_schedule_announce
actions:
  - action: tts.speak
    target:
      entity_id: tts.your_tts_engine   # your own TTS entity
    data:
      media_player_entity_id: media_player.your_speaker
      message: >
        {{ trigger.event.data.announcement }}
        Vacuum will start in about {{ trigger.event.data.announce_offset }} minutes.
  - action: vacuum_schedule.has_announced
    target:
      entity_id: "{{ trigger.event.data.schedule_entity }}"
    data:
      schedule_id: "{{ trigger.event.data.schedule_id }}"
```

Put `has_run` / `has_announced` straight after the step that does the work. If anything before it fails, the run is retried.

## Actions

All actions target a vacuum's schedule sensor.

| Action | What it does |
|---|---|
| `vacuum_schedule.add_schedule` | Add a run. Returns the new run. |
| `vacuum_schedule.update_schedule` | Change a run's settings. Returns the updated run. |
| `vacuum_schedule.delete_schedule` | Delete a run. |
| `vacuum_schedule.has_run` | Report that a run happened. |
| `vacuum_schedule.has_announced` | Report that an announcement was made. |
| `vacuum_schedule.get_room_names` | List the vacuum's room names. |
| `vacuum_schedule.get_rooms` | List the vacuum's rooms with their numbers and segments. |
| `vacuum_schedule.add_room` | Add a room. |
| `vacuum_schedule.update_room` | Rename a room or change its segment. |
| `vacuum_schedule.delete_room` | Delete a room that no schedule uses. |

## Looking ahead

The schedule sensor's `schedules` attribute lists every run with its next start time, mode and room. Use it in automations that need to prepare before a run, for example closing a door 15 minutes before a particular room is cleaned.

Technical details are in [docs/spec.md](docs/spec.md).
