/*
 * Smoke test for the cards in a simulated browser (jsdom) with a fake hass.
 * Run:  npm install --no-save jsdom@26 && node tests/cards_smoke.mjs
 */
import { JSDOM } from "jsdom";
import fs from "fs";
const cardsPath = new URL("../custom_components/vacuum_schedule/frontend/vacuum-schedule-cards.js", import.meta.url);
const code = fs.readFileSync(cardsPath, "utf8");
const dom = new JSDOM(`<!DOCTYPE html><body></body>`, { runScripts: "outside-only" });
const w = dom.window;
w.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
w.HTMLDialogElement.prototype.close = function () { this.open = false; };
// Home Assistant's frontend replaces form.elements with a collection whose
// iterator throws; do the same so the cards can't depend on it.
Object.defineProperty(w.HTMLFormElement.prototype, "elements", {
  get() { return { [Symbol.iterator]() { throw new Error("Method not implemented."); } }; },
});
w.eval(code);
const tick = () => new Promise((r) => setTimeout(r, 0));
let fails = 0;
const ok = (cond, msg) => { console.log((cond ? "PASS " : "FAIL ") + msg); if (!cond) fails++; };

const calls = [];
const schedules = [
  { id: "a", enabled: true, day_of_week: "sun", run_time: "20:30", run_window: 60, announce_offset: 15, announcement: "Pick up <toys>",
    room_number: 1, room_name: "Great Room", clean_mode: "Vac+Mop", vac_frequency: 1, mop_frequency: 2,
    run_window_start: "2026-12-14T20:30:00-05:00", announce_window_start: "2026-12-14T20:15:00-05:00", effective_clean_mode: "Vac+Mop" },
  { id: "b", enabled: false, day_of_week: "wed", run_time: "09:05", run_window: 60, announce_offset: 0, announcement: "",
    room_number: 2, room_name: "Kitchen & <Bar>", clean_mode: "Vac", vac_frequency: 1, mop_frequency: 1,
    run_window_start: "2026-12-17T09:05:00-05:00", announce_window_start: null, effective_clean_mode: "Vac" },
];
const hass = {
  themes: { darkMode: true },
  states: { "sensor.robot_schedule": { entity_id: "sensor.robot_schedule", state: "x", attributes: { friendly_name: "Robot Schedule", schedules } } },
  entities: { "sensor.robot_schedule": { platform: "vacuum_schedule" } },
  callWS: async (msg) => {
    calls.push(msg);
    if (msg.service === "get_room_names") return { response: { room_names: ["Great Room", "Kitchen & <Bar>"] } };
    if (msg.service === "get_rooms") return { response: { rooms: [{ room_number: 1, room_name: "Great Room", segment: 16 }] } };
    if (msg.service === "add_schedule" && msg.service_data.run_time === "23:30") throw { code: "service_validation_error", message: "The run window must end by midnight." };
    return msg.return_response ? { response: {} } : null;
  },
};

// Schedule card
const card = w.document.createElement("vacuum-schedule-card");
w.document.body.appendChild(card);
let threw = false; try { card.setConfig({}); } catch { threw = true; }
ok(threw, "setConfig without entity throws");
card.setConfig({ entity: "sensor.robot_schedule" });
card.hass = hass;
const root = card.shadowRoot;
const rows = root.querySelectorAll(".row");
ok(rows.length === 2, "two rows rendered");
const text = rows[0].querySelector(".next").textContent.replace(/\s+/g, " ").trim();
ok(text === "Sun 12/14 8:30 PM Vac+Mop announce at: 8:15 PM", `next run text: "${text}"`);
const text2 = rows[1].querySelector(".next").textContent.replace(/\s+/g, " ").trim();
ok(text2 === "Wed 12/17 9:05 AM Vac", `no-announce text: "${text2}"`);
ok(rows[1].classList.contains("disabled"), "disabled row marked");
ok(rows[1].innerHTML.includes("Kitchen &amp; &lt;Bar&gt;"), "room name escaped");
ok(card.getGridOptions().min_rows === 2, "grid options");

rows[0].querySelector('[data-action="toggle"]').click(); await tick();
let c = calls.at(-1);
ok(c.service === "update_schedule" && c.service_data.enabled === false && c.target.entity_id === "sensor.robot_schedule", "toggle calls update_schedule enabled=false");

rows[0].querySelector('[data-action="edit"]').click(); await tick(); await tick();
const dlg = root.querySelector("dialog"); const f = Object.fromEntries([...root.querySelector("form").querySelectorAll("[name]")].map(e=>[e.name,e]));
ok(dlg.open && root.querySelector("h2").textContent === "Edit schedule", "edit dialog open");
ok(f.room_name.value === "Great Room" && f.room_name.options.length === 2, "room select populated and selected");
ok(f.announcement.value === "Pick up <toys>", "announcement loaded");
ok(!root.querySelector('[data-freq="vac"]').hidden && !root.querySelector('[data-freq="mop"]').hidden, "both frequencies shown for Vac+Mop");
f.clean_mode.value = "Vac"; f.clean_mode.dispatchEvent(new w.Event("change"));
ok(root.querySelector('[data-freq="mop"]').hidden, "mop frequency hidden for Vac");
f.run_time.value = "21:00";
root.querySelector(".save").click(); await tick(); await tick();
c = calls.at(-1);
ok(c.service === "update_schedule" && c.service_data.schedule_id === "a" && c.service_data.run_time === "21:00" && c.service_data.clean_mode === "Vac" && c.service_data.mop_frequency === 2, "save sends update_schedule with fields");
ok(!dlg.open, "dialog closed after save");

// Delete needs two taps
rows[0].querySelector('[data-action="edit"]').click(); await tick(); await tick();
const del = root.querySelector(".delete");
const before = calls.length; del.click(); await tick();
ok(calls.length === before && del.textContent === "Tap again to delete", "first delete tap only arms");
del.click(); await tick();
c = calls.at(-1);
ok(c.service === "delete_schedule" && c.return_response === undefined, "second tap deletes without asking for a response");

// Add with validation error from integration
root.querySelector(".add").click(); await tick(); await tick();
ok(root.querySelector(".delete").hidden && f.room_name.value === "", "add dialog: no delete, room unselected");
f.room_name.value = "Kitchen & <Bar>"; f.run_time.value = "23:30";
root.querySelector(".save").click(); await tick(); await tick();
ok(dlg.open && root.querySelector(".dialog-error").textContent === "The run window must end by midnight.", "integration error shown in dialog");

// Room map card
const map = w.document.createElement("vacuum-room-map-card");
w.document.body.appendChild(map);
map.setConfig({});
map.hass = hass; await tick(); await tick();
const mr = map.shadowRoot;
ok(mr.querySelector(".picker select").value === "sensor.robot_schedule", "vacuum picker defaults to first sensor");
const mrows = mr.querySelectorAll(".row");
ok(mrows.length === 1 && mrows[0].textContent.replace(/\s+/g, " ").trim() === "1 Great Room 16", "room row rendered");
mr.querySelector(".add").click();
const mf = Object.fromEntries([...mr.querySelector("form").querySelectorAll("[name]")].map(e=>[e.name,e]));
ok(mr.querySelector(".number-field").hidden, "room number hidden when adding");
mf.room_name.value = "  Laundry "; mf.segment.value = "21";
mr.querySelector(".save").click(); await tick(); await tick();
c = calls.filter((x) => x.service === "add_room").at(-1);
ok(c && c.service_data.room_name === "Laundry" && c.service_data.segment === 21, "add_room sends trimmed name and number segment");
mr.querySelector(".row [data-action]").click();
ok(!mr.querySelector(".number-field").hidden && mr.querySelector(".readonly").textContent === "1", "edit shows read-only room number");

// Editor
const ed = w.document.createElement("vacuum-schedule-card-editor");
ed.setConfig({ entity: "sensor.robot_schedule" }); ed.hass = hass;
ok(ed.querySelector("ha-form") !== null, "editor creates ha-form");
ok(w.customCards.length === 2, "two cards registered in the card picker");
console.log(fails ? `${fails} FAILED` : "ALL PASSED");
process.exit(fails ? 1 : 0);
