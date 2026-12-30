import test from "node:test";
import assert from "node:assert/strict";
import { changes, upcoming } from "../services/watch.ts";
import { calendarInput } from "../services/calendar-input.ts";

const item = { id: "A", date: "2027-01-04", owner: "u", deps: [], status: "Draft" };
const before = { id: "p", me: "u", version: 3, tasks: [item], findings: [] };
const risk = { task: "A", reason: "Calendar conflict" };

test("deadline watch includes the third day, unfinished dependencies and overdue tasks", () => {
  const tasks = [
    { ...item, deps: ["X", "Y"], owner: "" },
    { ...item, id: "X", date: "2027-01-05" },
    { ...item, id: "Y", status: "Done" },
    { ...item, id: "Z", date: "2026-12-31" },
    { ...item, id: "missing", date: "" },
  ];
  const rows = upcoming({ ...before, tasks, assignmentRisks: [risk] }, "2027-01-01");
  assert.deepEqual(rows.map((r) => r.task.id), ["Z", "A"]);
  assert.equal(rows[0].when, "Overdue");
  assert.deepEqual(rows[1].reasons, ["Unassigned", "Waiting for X", risk.reason]);
});

test("watch announces new risks once and ignores stale and unrelated updates", () => {
  const after = { ...before, tasks: [{ ...item, status: "Blocked" }],
    assignmentRisks: [risk], findings: ["Blocked · A", "Deadline"] };
  assert.equal(changes(before, after), "New blockers · A · Assignment risks · A · 1 new inbox finding");
  assert.equal(changes(after, after), "");
  assert.equal(changes(after, before), "No longer marked blocked · A");
  for (const patch of [{ me: "v" }, { id: "q" }, { version: 2 }])
    assert.equal(changes(before, { ...after, ...patch }), "");
});

test("calendar requests remove private metadata and require explicit clearing", () => {
  const slot = { start: "2027-01-04T09:00", end: "2027-01-04T10:00" };
  assert.deepEqual(JSON.parse(calendarInput(JSON.stringify([{ ...slot, title: "Private" }]))), [slot]);
  assert.equal(calendarInput("[]"), "[]");
  for (const input of ["", "{}", "[null]", JSON.stringify(Array(201).fill(slot))])
    assert.throws(() => calendarInput(input));
});

test("calendar file keeps only busy periods and rejects unexpanded recurrence", async () => {
  const { calendarFile } = await import("../services/calendar-input.ts");
  const text = [
    "BEGIN:VCALENDAR", "BEGIN:VEVENT", "SUMMARY:Private", "LOCATION:Secret",
    "DTSTART;TZID=Asia/Kolkata:20270104T090000", "DTEND;TZID=Asia/Kolkata:20270104T110000",
    "END:VEVENT", "BEGIN:VEVENT", "TRANSP:TRANSPARENT", "END:VEVENT", "END:VCALENDAR",
  ].join("\r\n");
  assert.deepEqual(calendarFile(text, "Asia/Kolkata"), [
    {start:"2027-01-04T09:00:00",end:"2027-01-04T11:00:00"},
  ]);
  assert.throws(() => calendarFile(text.replace("SUMMARY:Private","RRULE:FREQ=WEEKLY"),"Asia/Kolkata"));
  assert.throws(() => calendarFile(text,"UTC"));
  assert.throws(() => calendarFile(text.replace("20270104","20270231"),"Asia/Kolkata"));
});

test("Google availability requests only primary free/busy and fails closed", async t => {
  const { googleBusy } = await import("../services/calendar-input.ts");
  const period = { start:"2027-01-02T08:00:00Z", end:"2027-01-02T10:00:00Z" };
  let primary = { busy: [{...period, title:"Private"}] };
  t.mock.method(globalThis,"fetch", async (url, options) => {
    assert.equal(url,"https://www.googleapis.com/calendar/v3/freeBusy");
    assert.equal(options.credentials,"omit");
    assert.equal(options.redirect,"error");
    assert.deepEqual(JSON.parse(options.body),{timeMin:"2027-01-01T00:00:00.000Z",
      timeMax:"2027-01-15T00:00:00.000Z",items:[{id:"primary"}]});
    return Response.json({calendars:{primary}});
  });
  const request = () => googleBusy("test", new Date("2027-01-01"), new AbortController().signal);
  assert.deepEqual(await request(),[period]);
  primary = { errors:[{reason:"notFound"}],busy:[] };
  await assert.rejects(request());
  primary = {busy:[]};
  await assert.rejects(request());
});
