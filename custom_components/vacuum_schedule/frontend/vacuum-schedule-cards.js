/*
 * Vacuum Schedule cards: vacuum-schedule-card and vacuum-room-map-card.
 * Served and registered by the vacuum_schedule integration. Plain custom
 * elements with no dependencies, styled to match Mushroom cards.
 */

const DOMAIN = "vacuum_schedule";
const DAYS = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"];
const DAY_SHORT = { sun: "Sun", mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat" };
const DAY_LONG = {
  sun: "Sunday", mon: "Monday", tue: "Tuesday", wed: "Wednesday",
  thu: "Thursday", fri: "Friday", sat: "Saturday",
};
const MODES = ["Vac", "Mop", "Vac+Mop"];

// Helpers ---------------------------------------------------------------------

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

/** Read the wall-clock time from an ISO string in Home Assistant's time zone. */
function parseIso(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || "");
  return m ? { month: +m[2], day: +m[3], hour: +m[4], minute: +m[5] } : null;
}

function formatTime(p) {
  const hour = p.hour % 12 || 12;
  return `${hour}:${String(p.minute).padStart(2, "0")} ${p.hour < 12 ? "AM" : "PM"}`;
}

function errorText(err) {
  return (err && (err.message || err.code)) || String(err);
}

/** Call a vacuum_schedule action on one schedule sensor. */
async function callAction(hass, service, entityId, data = {}, withResponse = true) {
  const message = {
    type: "call_service",
    domain: DOMAIN,
    service,
    service_data: data,
    target: { entity_id: entityId },
  };
  if (withResponse) message.return_response = true;
  const result = await hass.callWS(message);
  return result ? result.response : undefined;
}

function scheduleSensors(hass) {
  return Object.keys(hass.states)
    .filter((id) => hass.entities?.[id]?.platform === DOMAIN)
    .sort();
}

/**
 * Map a form's named controls by name. Uses querySelectorAll rather than
 * form.elements: Home Assistant's frontend replaces form.elements with a
 * polyfill whose iterator throws "Method not implemented."
 */
function formFields(form) {
  return Object.fromEntries([...form.querySelectorAll("[name]")].map((el) => [el.name, el]));
}

function fireConfigChanged(el, config) {
  el.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
}

/** Make [data-action] elements work with Enter and Space like a click. */
function keyboardClick(root) {
  root.addEventListener("keydown", (ev) => {
    if ((ev.key === "Enter" || ev.key === " ") && ev.target.matches?.("[data-action]")) {
      ev.preventDefault();
      ev.target.click();
    }
  });
}

/** A Delete button that needs a second tap to confirm. */
function armDelete(button, label = "Delete") {
  if (button.dataset.armed) return true;
  button.dataset.armed = "1";
  button.textContent = "Tap again to delete";
  clearTimeout(button._disarm);
  button._disarm = setTimeout(() => disarmDelete(button, label), 4000);
  return false;
}

function disarmDelete(button, label = "Delete") {
  delete button.dataset.armed;
  button.textContent = label;
  clearTimeout(button._disarm);
}

// Shared styles -------------------------------------------------------------

const STYLES = `
  :host { display: block; height: 100%; }
  ha-card {
    height: 100%;
    display: flex;
    flex-direction: column;
    background: none;
    border: none;
    box-shadow: none;
    overflow: hidden;
  }
  .header, .row {
    display: grid;
    grid-template-columns: var(--vs-columns);
    gap: var(--vs-gap, 8px);
    align-items: stretch;
  }
  /* Headings use the Mushroom title card's subtitle style. */
  .header {
    flex: none;
    align-items: center;
    padding: 0 0 var(--vs-gap, 8px);
    color: var(--mush-subtitle-color, var(--secondary-text-color));
    font-size: var(--mush-subtitle-font-size, 16px);
    font-weight: var(--mush-subtitle-font-weight, normal);
    line-height: var(--mush-subtitle-line-height, 24px);
    letter-spacing: var(--mush-subtitle-letter-spacing, 0px);
  }
  .header .last { display: flex; align-items: center; justify-content: space-between; }
  .body {
    flex: 1 1 auto;
    min-height: 0;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: var(--vs-gap, 8px);
  }
  .tile {
    box-sizing: border-box;
    min-height: calc(var(--mush-icon-size, 36px) + 2 * var(--mush-spacing, 12px));
    padding: var(--mush-spacing, 12px);
    display: flex;
    align-items: center;
    background: var(--ha-card-background, var(--card-background-color, #fff));
    border-radius: var(--ha-card-border-radius, 12px);
    border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--divider-color, #e0e0e0));
    box-shadow: var(--ha-card-box-shadow, none);
    color: var(--primary-text-color);
    font-size: var(--mush-card-primary-font-size, 14px);
    font-weight: var(--mush-card-primary-font-weight, 500);
    line-height: var(--mush-card-primary-line-height, 20px);
    overflow-wrap: anywhere;
  }
  [data-action] { cursor: pointer; }
  [data-action]:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 1px; }
  .center { justify-content: center; }
  .shape {
    flex: none;
    width: var(--mush-icon-size, 36px);
    height: var(--mush-icon-size, 36px);
    border-radius: var(--mush-icon-border-radius, 50%);
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--vs-icon-color);
    background: color-mix(in srgb, var(--vs-icon-color) 20%, transparent);
    --mdc-icon-size: 20px;
  }
  .add {
    border: none;
    background: none;
    color: var(--primary-text-color);
    cursor: pointer;
    padding: 0;
    width: 32px;
    height: 32px;
    border-radius: 50%;
    --mdc-icon-size: 22px;
  }
  .add:hover { background: color-mix(in srgb, var(--primary-text-color) 10%, transparent); }
  .empty, .message { color: var(--secondary-text-color); padding: var(--mush-spacing, 12px) 0; font-size: 14px; }
  .message.error { color: var(--error-color, #db4437); }
  .message:empty { display: none; }

  dialog {
    color-scheme: var(--vs-color-scheme, light);
    width: min(92vw, 480px);
    box-sizing: border-box;
    padding: 20px;
    border: none;
    border-radius: var(--ha-dialog-border-radius, 24px);
    background: var(--mdc-theme-surface, var(--card-background-color, #fff));
    color: var(--primary-text-color);
    font-family: var(--ha-font-family-body, var(--paper-font-body1_-_font-family, inherit));
  }
  dialog::backdrop { background: rgba(0, 0, 0, 0.5); }
  dialog h2 { margin: 0 0 16px; font-size: 20px; font-weight: 500; }
  .form { display: grid; grid-template-columns: 1fr 1fr; gap: 12px 16px; }
  .form label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--secondary-text-color); }
  .form .wide { grid-column: 1 / -1; }
  .form .check { flex-direction: row; align-items: center; gap: 8px; font-size: 14px; color: var(--primary-text-color); }
  .form .readonly { font-size: 16px; color: var(--primary-text-color); padding: 8px 0; }
  .form [hidden] { display: none; }
  input, select, textarea {
    font: inherit;
    font-size: 16px;
    color: var(--primary-text-color);
    background: var(--input-fill-color, var(--secondary-background-color, #f5f5f5));
    border: none;
    border-bottom: 1px solid var(--input-idle-line-color, var(--secondary-text-color));
    border-radius: 4px 4px 0 0;
    padding: 8px;
    min-width: 0;
  }
  input:focus, select:focus, textarea:focus { outline: none; border-bottom: 2px solid var(--primary-color); }
  input[type="checkbox"] { width: 20px; height: 20px; accent-color: var(--primary-color); }
  textarea { resize: vertical; min-height: 60px; }
  .buttons { display: flex; gap: 8px; margin-top: 20px; align-items: center; }
  .buttons .spacer { flex: 1; }
  .buttons button {
    font: inherit;
    font-size: 14px;
    font-weight: 500;
    border: none;
    border-radius: 20px;
    padding: 8px 16px;
    cursor: pointer;
    background: none;
    color: var(--primary-color);
  }
  .buttons button.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .buttons button.danger { color: var(--error-color, #db4437); }
  .buttons button[hidden] { display: none; }
  .buttons button:disabled { opacity: 0.5; cursor: default; }
`;

/** Base for both cards: shadow DOM, theme-aware dialog, sections sizing. */
class VsCardBase extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, min_rows: 2 };
  }

  _setDialogScheme() {
    const dark = this._hass?.themes?.darkMode;
    this.style.setProperty("--vs-color-scheme", dark ? "dark" : "light");
  }

  _showDialog() {
    this._setDialogScheme();
    this._dialogMessage.textContent = "";
    this._dialog.showModal();
  }

  _dialogError(err) {
    this._dialogMessage.textContent = errorText(err);
  }
}

// vacuum-schedule-card ---------------------------------------------------------

class VacuumScheduleCard extends VsCardBase {
  static getConfigElement() {
    return document.createElement("vacuum-schedule-card-editor");
  }

  static getStubConfig(hass) {
    return { entity: scheduleSensors(hass)[0] || "" };
  }

  setConfig(config) {
    if (!config || !config.entity) {
      throw new Error("Choose a Vacuum Schedule sensor (entity).");
    }
    this._config = config;
    this._stateObj = undefined;
    this._build();
    if (this._hass) this.hass = this._hass;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._config) return;
    const stateObj = hass.states[this._config.entity];
    if (stateObj !== this._stateObj) {
      this._stateObj = stateObj;
      this._renderRows();
    }
  }

  getCardSize() {
    return 1 + Math.max(1, this._schedules().length);
  }

  _schedules() {
    return this._stateObj?.attributes?.schedules || [];
  }

  _build() {
    this.shadowRoot.innerHTML = `
      <style>${STYLES}
        :host { --vs-columns: calc(var(--mush-icon-size, 36px) + 2 * var(--mush-spacing, 12px)) minmax(80px, 1fr) minmax(0, 2.6fr); }
        .row .toggle { --vs-icon-color: var(--green-color, #4caf50); }
        .row.disabled .toggle { --vs-icon-color: var(--disabled-color, #9e9e9e); }
        .row.busy .toggle { opacity: 0.5; pointer-events: none; }
        .next .day { font-weight: bold; color: var(--primary-text-color); }
        .next .when, .next .at { font-weight: normal; color: var(--primary-text-color); }
        .next .mode { font-weight: normal; color: var(--cyan-color, #00bcd4); }
        .next .label { font-weight: normal; color: var(--secondary-text-color); }
        .row.disabled .next .text { opacity: 0.45; }
      </style>
      <ha-card>
        <div class="header">
          <span>Enabled</span><span>Room</span>
          <span class="last">Next Run
            <button class="add" title="Add schedule" aria-label="Add schedule"><ha-icon icon="mdi:plus"></ha-icon></button>
          </span>
        </div>
        <div class="body"></div>
        <div class="message error card-error"></div>
      </ha-card>
      <dialog>
        <h2></h2>
        <form class="form" method="dialog">
          <label class="check wide"><input type="checkbox" name="enabled"> Enabled</label>
          <label>Day of week
            <select name="day_of_week">${DAYS.map((d) => `<option value="${d}">${DAY_LONG[d]}</option>`).join("")}</select>
          </label>
          <label>Run time <input type="time" name="run_time" required></label>
          <label>Run window (min) <input type="number" name="run_window" min="1" max="1440" step="1" required></label>
          <label>Announce offset (min) <input type="number" name="announce_offset" min="0" max="1440" step="1" required></label>
          <label class="wide">Announcement <textarea name="announcement" rows="2"></textarea></label>
          <label class="wide">Room <select name="room_name" required></select></label>
          <label>Clean mode
            <select name="clean_mode">${MODES.map((m) => `<option value="${m}">${m}</option>`).join("")}</select>
          </label>
          <span></span>
          <label data-freq="vac">Vac frequency (weeks) <input type="number" name="vac_frequency" min="1" max="52" step="1" required></label>
          <label data-freq="mop">Mop frequency (weeks) <input type="number" name="mop_frequency" min="1" max="52" step="1" required></label>
        </form>
        <div class="message error dialog-error"></div>
        <div class="buttons">
          <button class="danger delete" type="button">Delete</button>
          <span class="spacer"></span>
          <button class="cancel" type="button">Cancel</button>
          <button class="primary save" type="button">Save</button>
        </div>
      </dialog>
    `;
    const root = this.shadowRoot;
    this._body = root.querySelector(".body");
    this._cardError = root.querySelector(".card-error");
    this._dialog = root.querySelector("dialog");
    this._form = root.querySelector("form");
    this._fields = formFields(this._form);
    this._dialogMessage = root.querySelector(".dialog-error");

    root.querySelector(".add").addEventListener("click", () => this._openDialog(null));
    this._body.addEventListener("click", (ev) => this._onBodyClick(ev));
    keyboardClick(this._body);
    this._fields.clean_mode.addEventListener("change", () => this._updateFrequencyFields());
    this._form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      this._save();
    });
    root.querySelector(".cancel").addEventListener("click", () => this._dialog.close());
    root.querySelector(".save").addEventListener("click", () => this._save());
    root.querySelector(".delete").addEventListener("click", (ev) => this._delete(ev.currentTarget));
  }

  _renderRows() {
    if (!this._body) return;
    if (!this._stateObj) {
      this._body.innerHTML = `<div class="empty">Entity ${esc(this._config.entity)} not found.</div>`;
      return;
    }
    const schedules = this._schedules();
    if (!schedules.length) {
      this._body.innerHTML = `<div class="empty">No schedules yet. Tap + to add one.</div>`;
      return;
    }
    this._body.innerHTML = schedules.map((s) => this._rowHtml(s)).join("");
  }

  _rowHtml(s) {
    const icon = s.enabled ? "mdi:toggle-switch-outline" : "mdi:toggle-switch-off-outline";
    return `
      <div class="row ${s.enabled ? "" : "disabled"}" data-id="${esc(s.id)}">
        <div class="tile center toggle" data-action="toggle" role="switch" tabindex="0"
             aria-checked="${s.enabled}" title="${s.enabled ? "Disable" : "Enable"}">
          <div class="shape"><ha-icon icon="${icon}"></ha-icon></div>
        </div>
        <div class="tile" data-action="edit" tabindex="0">${esc(s.room_name ?? "—")}</div>
        <div class="tile next" data-action="edit" tabindex="0"><span class="text">${this._nextRunHtml(s)}</span></div>
      </div>`;
  }

  _nextRunHtml(s) {
    const start = parseIso(s.run_window_start);
    const day = `<span class="day">${DAY_SHORT[s.day_of_week] || esc(s.day_of_week)}</span>`;
    if (!start) return `${day} <span class="label">no upcoming run</span>`;
    let html = `${day} <span class="when">${start.month}/${start.day} ${formatTime(start)}</span>`;
    html += ` <span class="mode">${esc(s.effective_clean_mode)}</span>`;
    const announce = parseIso(s.announce_window_start);
    if (announce) {
      html += ` <span class="label">announce at:</span> <span class="at">${formatTime(announce)}</span>`;
    }
    return html;
  }

  _onBodyClick(ev) {
    const target = ev.target.closest("[data-action]");
    const row = target?.closest(".row");
    if (!row) return;
    const schedule = this._schedules().find((s) => s.id === row.dataset.id);
    if (!schedule) return;
    if (target.dataset.action === "toggle") this._toggle(schedule, row);
    else this._openDialog(schedule);
  }

  async _toggle(schedule, row) {
    row.classList.add("busy");
    this._cardError.textContent = "";
    try {
      await callAction(this._hass, "update_schedule", this._config.entity, {
        schedule_id: schedule.id,
        enabled: !schedule.enabled,
      });
    } catch (err) {
      row.classList.remove("busy");
      this._cardError.textContent = errorText(err);
    }
  }

  async _openDialog(schedule) {
    this._editing = schedule;
    const f = this._fields;
    this.shadowRoot.querySelector("h2").textContent = schedule ? "Edit schedule" : "Add schedule";
    const deleteButton = this.shadowRoot.querySelector(".delete");
    deleteButton.hidden = !schedule;
    disarmDelete(deleteButton);

    const s = schedule || {
      enabled: true, day_of_week: "sun", run_time: "", run_window: 60, announce_offset: 0,
      announcement: "", room_name: "", clean_mode: "Vac", vac_frequency: 1, mop_frequency: 1,
    };
    f.enabled.checked = !!s.enabled;
    f.day_of_week.value = s.day_of_week;
    f.run_time.value = s.run_time;
    f.run_window.value = s.run_window;
    f.announce_offset.value = s.announce_offset;
    f.announcement.value = s.announcement || "";
    f.clean_mode.value = s.clean_mode;
    f.vac_frequency.value = s.vac_frequency;
    f.mop_frequency.value = s.mop_frequency;
    this._updateFrequencyFields();
    f.room_name.innerHTML = "";
    this._showDialog();

    try {
      const { room_names: names } = await callAction(this._hass, "get_room_names", this._config.entity);
      if (s.room_name && !names.includes(s.room_name)) names.push(s.room_name);
      f.room_name.innerHTML =
        (s.room_name ? "" : `<option value="" disabled selected>Choose a room</option>`) +
        names.map((n) => `<option value="${esc(n)}">${esc(n)}</option>`).join("");
      if (s.room_name) f.room_name.value = s.room_name;
      if (!names.length) this._dialogMessage.textContent = "This vacuum has no rooms yet. Add them with the Vacuum Room Map card.";
    } catch (err) {
      this._dialogError(err);
    }
  }

  _updateFrequencyFields() {
    const mode = this._fields.clean_mode.value;
    this._form.querySelector('[data-freq="vac"]').hidden = !(mode === "Vac" || mode === "Vac+Mop");
    this._form.querySelector('[data-freq="mop"]').hidden = !(mode === "Mop" || mode === "Vac+Mop");
  }

  async _save() {
    const f = this._fields;
    for (const el of Object.values(f)) {
      if (!el.closest("[hidden]") && el.checkValidity && !el.checkValidity()) {
        el.reportValidity();
        return;
      }
    }
    const data = {
      enabled: f.enabled.checked,
      day_of_week: f.day_of_week.value,
      run_time: f.run_time.value,
      run_window: Number(f.run_window.value),
      announce_offset: Number(f.announce_offset.value),
      announcement: f.announcement.value,
      room_name: f.room_name.value,
      clean_mode: f.clean_mode.value,
      vac_frequency: Number(f.vac_frequency.value),
      mop_frequency: Number(f.mop_frequency.value),
    };
    const save = this.shadowRoot.querySelector(".save");
    save.disabled = true;
    try {
      if (this._editing) {
        await callAction(this._hass, "update_schedule", this._config.entity, { schedule_id: this._editing.id, ...data });
      } else {
        await callAction(this._hass, "add_schedule", this._config.entity, data);
      }
      this._dialog.close();
    } catch (err) {
      this._dialogError(err);
    } finally {
      save.disabled = false;
    }
  }

  async _delete(button) {
    if (!armDelete(button)) return;
    disarmDelete(button);
    try {
      await callAction(this._hass, "delete_schedule", this._config.entity, { schedule_id: this._editing.id }, false);
      this._dialog.close();
    } catch (err) {
      this._dialogError(err);
    }
  }
}

// vacuum-room-map-card --------------------------------------------------------

class VacuumRoomMapCard extends VsCardBase {
  static getConfigElement() {
    return document.createElement("vacuum-room-map-card-editor");
  }

  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    this._config = config || {};
    this._entity = this._config.entity || undefined;
    this._rooms = undefined;
    this._build();
    if (this._hass) this.hass = this._hass;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._config) return;
    const sensors = scheduleSensors(hass);
    const sensorsKey = sensors.join(",");
    if (sensorsKey !== this._sensorsKey) {
      this._sensorsKey = sensorsKey;
      if (!this._entity || !sensors.includes(this._entity)) this._entity = sensors[0];
      this._renderPicker(sensors);
      this._loadRooms();
    }
    // Room renames show up in the sensor's attributes; reload when it changes.
    const stateObj = this._entity ? hass.states[this._entity] : undefined;
    if (stateObj !== this._stateObj) {
      const first = this._stateObj === undefined;
      this._stateObj = stateObj;
      if (!first) this._loadRooms();
    }
  }

  getCardSize() {
    return 2 + Math.max(1, this._rooms?.length || 0);
  }

  _build() {
    this.shadowRoot.innerHTML = `
      <style>${STYLES}
        :host { --vs-columns: minmax(70px, 1fr) minmax(0, 3fr) minmax(70px, 1fr); }
        .picker { flex: none; margin-bottom: var(--vs-gap, 8px); }
        .picker select {
          width: 100%;
          box-sizing: border-box;
          background: var(--ha-card-background, var(--card-background-color, #fff));
          border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--divider-color, #e0e0e0));
          border-radius: var(--ha-card-border-radius, 12px);
          padding: var(--mush-spacing, 12px);
          font-size: var(--mush-card-primary-font-size, 14px);
          font-weight: var(--mush-card-primary-font-weight, 500);
          color-scheme: var(--vs-color-scheme, light);
        }
      </style>
      <ha-card>
        <div class="picker"><select aria-label="Vacuum"></select></div>
        <div class="header">
          <span>Room Number</span><span>Room Name</span>
          <span class="last">Segment
            <button class="add" title="Add room" aria-label="Add room"><ha-icon icon="mdi:plus"></ha-icon></button>
          </span>
        </div>
        <div class="body"></div>
        <div class="message error card-error"></div>
      </ha-card>
      <dialog>
        <h2></h2>
        <form class="form" method="dialog">
          <label class="number-field">Room number <span class="readonly"></span></label>
          <span class="number-field"></span>
          <label class="wide">Room name <input type="text" name="room_name" required maxlength="100"></label>
          <label>Segment <input type="number" name="segment" min="0" step="1" required></label>
        </form>
        <div class="message error dialog-error"></div>
        <div class="buttons">
          <button class="danger delete" type="button">Delete</button>
          <span class="spacer"></span>
          <button class="cancel" type="button">Cancel</button>
          <button class="primary save" type="button">Save</button>
        </div>
      </dialog>
    `;
    const root = this.shadowRoot;
    this._picker = root.querySelector(".picker select");
    this._body = root.querySelector(".body");
    this._cardError = root.querySelector(".card-error");
    this._dialog = root.querySelector("dialog");
    this._form = root.querySelector("form");
    this._fields = formFields(this._form);
    this._dialogMessage = root.querySelector(".dialog-error");
    this._sensorsKey = undefined;
    this._stateObj = undefined;

    this._picker.addEventListener("change", () => {
      this._entity = this._picker.value;
      this._stateObj = this._hass.states[this._entity];
      this._loadRooms();
    });
    root.querySelector(".add").addEventListener("click", () => this._openDialog(null));
    this._body.addEventListener("click", (ev) => {
      const row = ev.target.closest("[data-action]")?.closest(".row");
      const room = row && this._rooms?.find((r) => String(r.room_number) === row.dataset.number);
      if (room) this._openDialog(room);
    });
    keyboardClick(this._body);
    this._form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      this._save();
    });
    root.querySelector(".cancel").addEventListener("click", () => this._dialog.close());
    root.querySelector(".save").addEventListener("click", () => this._save());
    root.querySelector(".delete").addEventListener("click", (ev) => this._delete(ev.currentTarget));
  }

  _renderPicker(sensors) {
    this._setDialogScheme();
    this._picker.innerHTML = sensors
      .map((id) => {
        const name = this._hass.states[id]?.attributes?.friendly_name || id;
        return `<option value="${esc(id)}">${esc(name)}</option>`;
      })
      .join("");
    if (this._entity) this._picker.value = this._entity;
  }

  async _loadRooms() {
    if (!this._entity) {
      this._rooms = [];
      this._body.innerHTML = `<div class="empty">No vacuums set up. Add one under Settings → Devices &amp; services → Vacuum Schedule.</div>`;
      return;
    }
    const entity = this._entity;
    try {
      const { rooms } = await callAction(this._hass, "get_rooms", entity);
      if (entity !== this._entity) return;
      this._rooms = rooms;
      this._cardError.textContent = "";
      this._renderRows();
    } catch (err) {
      this._cardError.textContent = errorText(err);
    }
  }

  _renderRows() {
    if (!this._rooms.length) {
      this._body.innerHTML = `<div class="empty">No rooms yet. Tap + to add one.</div>`;
      return;
    }
    this._body.innerHTML = this._rooms
      .map((r) => `
        <div class="row" data-number="${esc(r.room_number)}">
          <div class="tile" data-action="edit" tabindex="0">${esc(r.room_number)}</div>
          <div class="tile" data-action="edit" tabindex="0">${esc(r.room_name)}</div>
          <div class="tile" data-action="edit" tabindex="0">${esc(r.segment)}</div>
        </div>`)
      .join("");
  }

  _openDialog(room) {
    this._editing = room;
    const root = this.shadowRoot;
    root.querySelector("h2").textContent = room ? "Edit room" : "Add room";
    root.querySelectorAll(".number-field").forEach((el) => (el.hidden = !room));
    root.querySelector(".readonly").textContent = room ? room.room_number : "";
    const deleteButton = root.querySelector(".delete");
    deleteButton.hidden = !room;
    disarmDelete(deleteButton);
    this._fields.room_name.value = room ? room.room_name : "";
    this._fields.segment.value = room ? room.segment : "";
    this._showDialog();
  }

  async _save() {
    const f = this._fields;
    if (!f.room_name.value.trim()) {
      f.room_name.setCustomValidity("Enter a room name.");
    } else {
      f.room_name.setCustomValidity("");
    }
    for (const el of [f.room_name, f.segment]) {
      if (!el.checkValidity()) {
        el.reportValidity();
        return;
      }
    }
    const data = { room_name: f.room_name.value.trim(), segment: Number(f.segment.value) };
    const save = this.shadowRoot.querySelector(".save");
    save.disabled = true;
    try {
      if (this._editing) {
        await callAction(this._hass, "update_room", this._entity, { room_number: this._editing.room_number, ...data });
      } else {
        await callAction(this._hass, "add_room", this._entity, data);
      }
      this._dialog.close();
      await this._loadRooms();
    } catch (err) {
      this._dialogError(err);
    } finally {
      save.disabled = false;
    }
  }

  async _delete(button) {
    if (!armDelete(button)) return;
    disarmDelete(button);
    try {
      await callAction(this._hass, "delete_room", this._entity, { room_number: this._editing.room_number }, false);
      this._dialog.close();
      await this._loadRooms();
    } catch (err) {
      this._dialogError(err);
    }
  }
}

// Card editors (shown in the dashboard's card editor) ----------------------------

class VsEntityEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _render() {
    if (!this._hass || !this._config) return;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = () => "Vacuum Schedule sensor";
      this._form.computeHelper = () => this.constructor.helper;
      this._form.addEventListener("value-changed", (ev) => {
        const config = { ...this._config, ...ev.detail.value };
        if (!config.entity) delete config.entity;
        this._config = config;
        fireConfigChanged(this, config);
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.data = this._config;
    this._form.schema = [
      {
        name: "entity",
        required: this.constructor.required,
        selector: { entity: { filter: { integration: DOMAIN, domain: "sensor" } } },
      },
    ];
  }
}

class VacuumScheduleCardEditor extends VsEntityEditor {
  static required = true;
  static helper = "The schedule sensor of the vacuum to show.";
}

class VacuumRoomMapCardEditor extends VsEntityEditor {
  static required = false;
  static helper = "Optional: the vacuum selected when the card opens.";
}

// Registration --------------------------------------------------------------

const ELEMENTS = {
  "vacuum-schedule-card": VacuumScheduleCard,
  "vacuum-room-map-card": VacuumRoomMapCard,
  "vacuum-schedule-card-editor": VacuumScheduleCardEditor,
  "vacuum-room-map-card-editor": VacuumRoomMapCardEditor,
};
for (const [name, cls] of Object.entries(ELEMENTS)) {
  if (!customElements.get(name)) customElements.define(name, cls);
}

window.customCards = window.customCards || [];
for (const card of [
  { type: "vacuum-schedule-card", name: "Vacuum Schedule", description: "A vacuum's weekly runs: enable, add, edit and delete them." },
  { type: "vacuum-room-map-card", name: "Vacuum Room Map", description: "Manage each vacuum's rooms and segment IDs." },
]) {
  if (!window.customCards.some((c) => c.type === card.type)) window.customCards.push(card);
}
