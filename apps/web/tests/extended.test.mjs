import test from "node:test";
import assert from "node:assert/strict";
import { seed } from "./support/fixtures.ts";
import { reduce } from "./support/mock.ts";
import { forecast, allocate, ics } from "../services/planning.ts";
import {
  parseCaptions,
  segments,
  dueDate,
  speakerId,
} from "../services/transcript.ts";
import { gates, shift } from "../services/domain.ts";
import { http, endpoint } from "../services/http.ts";
test("FR01 invitation is single use and consent defaults off", () => {
  const p = reduce(seed(), {
    type: "invitations",
    email: "new@example.test",
    role: "Developer",
  });
  const command = {
    type: "invitationActions",
    action: "redeem",
    code: p.access[0].code,
    name: "Alex",
  };
  const result = reduce(p, command);
  assert.equal(result.members.at(-1).consent, false);
  assert.equal(result.invitations.length, 0);
  assert.throws(() => reduce(result, command));
  assert.throws(() =>
    reduce(reduce(p, { ...command, action: "revoke" }), command),
  );
});
test("FR06 captions retain language, mapping and uncertain speakers", () => {
  const [s] = segments(
    parseCaptions("WEBVTT\n\n00:01.000 --> 00:03.000\n<v Priya>నమస్కారం</v>"),
  );
  assert.equal(s.end, "00:03");
  assert.equal(s.body, "నమస్కారం");
  assert.ok(speakerId(seed(), s.speaker));
  assert.equal(speakerId(seed(), "Unknown"), "");
  assert.equal(dueDate("tomorrow", "2026-12-31"), "2027-01-01");
  assert.equal(dueDate("2026-02-30", "2026-01-01"), "");
});
test("FR10 future promise to finish is a commitment, with evidence", () => {
  const p = seed();
  p.sources[0].text = "09:00 Priya: I will finish PB-103 tomorrow";
  const q = reduce(p, { type: "extract", id: "SU-01@1" }).proposals[0];
  assert.equal(q.record.kind, "Commitment");
  assert.equal(q.quote, p.sources[0].text);
  assert.equal(q.record.due, shift(p.sources[0].date, 1));
  assert.equal(q.status, "Needs clarification");
});
test("FR12 forecast and batch allocation abstain on unknown estimates", () => {
  const p = seed();
  assert.equal(forecast(p).find((x) => x.task.id === "PB-112").end, "");
  assert.equal(allocate(p).find((x) => x.id === "PB-112").owner, "");
  assert.ok(!allocate(p).some((x) => x.id === "PB-103"));
});
test("T16 downstream changes require exact predecessor approval", () => {
  const p = seed();
  p.tasks.forEach((t) => (t.owner = ""));
  const next = reduce(p, {
    type: "replans",
    id: "PB-102",
    date: shift(p.tasks[1].date, 7),
    option: "Shift",
  });
  const cmd = (id) => {
    const q = next.proposals.find((x) => x.task === id && x.patch.date);
    return {
      type: "proposals",
      op: "approve",
      revision: q.revision,
      hash: q.hash,
      id: q.id,
    };
  };
  const before = cmd("PB-102"),
    after = cmd("PB-103");
  assert.throws(() => reduce(next, after), /predecessor/);
  assert.equal(
    reduce(next, { ...before, op: "reject" }).proposals.find(
      (q) => q.id === after.id,
    ).status,
    "Stale",
  );
  assert.equal(
    reduce(reduce(next, before), after).tasks.find((x) => x.id === "PB-103")
      .revision,
    2,
  );
});
test("FR13 current commit and complete criterion coverage required", () => {
  const p = seed(),
    t = p.tasks[0],
    scope = p.artifacts.find((a) => a.id === t.requirement);
  const event = {
    task: t.id,
    revision: t.revision,
    scope: "REQ-1@1",
    kind: "CI",
    outcome: "Passed",
    commit: "a",
  };
  p.events = [event, { ...event, kind: "QA", commit: "b" }];
  assert.equal(gates(p, t).QA, false);
  for (const criterion of scope.body.split("\n"))
    p.events.push({ ...event, kind: "QA", criterion });
  assert.equal(gates(p, t).QA, true);
  p.events.push({ ...event, kind: "PR merged", commit: "b" });
  assert.equal(gates(p, t).CI, false);
});
test("T09 unknown results require reconciliation, pause prevents retry", () => {
  const p = reduce(seed(), { type: "simulate", source: "Plane write" });
  const c = { type: "recovery", id: p.jobs[0].id, action: "retry" };
  assert.throws(() => reduce(p, c));
  const x = reduce(p, { ...c, action: "reconcile" });
  assert.equal(reduce(x, c).jobs[0].status, "Complete");
  x.policy.paused = true;
  assert.throws(() => reduce(x, c));
  assert.throws(() => endpoint({ type: "simulate" }));
});
test("T21 Plane disconnect freezes writes and reconnect invalidates proposals", () => {
  const c = {
    type: "integrations",
    adapter: "Plane",
    enabled: true,
    scope: "Atlas",
  };
  const x = reduce(reduce(seed(), c), { ...c, enabled: false });
  assert.throws(() => reduce(x, { type: "tasks", task: x.tasks[0] }), /stale/);
  assert.equal(reduce(x, c).proposals[0].status, "Stale");
});
test("ICS folds UTF8 content and prevents injected event lines", () => {
  const p = seed();
  const eventCount = ics(p).split("\r\nBEGIN:VEVENT").length;
  p.tasks[0].title = "వ".repeat(99) + "\nBEGIN:VEVENT";
  const text = ics(p);
  assert.equal(text.split("\r\nBEGIN:VEVENT").length, eventCount);
  assert.ok(text.split("\r\n").every((s) => Buffer.byteLength(s) <= 75));
});
test("HTTP invitation and recording use scoped, encoded paths and CSRF", async (t) => {
  const service = http("/api"),
    calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push([url, options]);
    return Response.json({ csrf: "key" });
  });
  await service.session();
  await service.respond("a/b", true);
  await service.deleteRecording("p/x", "r/y");
  assert.equal(calls[1][0], "/api/auth/invitations/a%2Fb");
  assert.equal(calls[2][0], "/api/projects/p%2Fx/recordings/r%2Fy/purge");
  assert.equal(calls[2][1].headers["X-CSRF-Token"], "key");
});
test("FR13 each definition item must pass on the same commit", () => {
  const p = seed(),
    t = p.tasks[0],
    def = p.artifacts.find((a) => a.kind === "Definition of done");
  def.body = "Review\nAccessibility";
  const event = {
    task: t.id,
    revision: t.revision,
    scope: "REQ-1@1",
    kind: "CI",
    outcome: "Passed",
    commit: "a",
  };
  const kind = "Checklist DOD-1@1";
  p.events = [event, { ...event, kind, check: "Review" }];
  assert.equal(gates(p, t)["Checklist · Review"], true);
  assert.equal(gates(p, t)["Checklist · Accessibility"], false);
  p.events.push({ ...event, kind, check: "Accessibility" });
  assert.equal(gates(p, t)["Checklist · Accessibility"], true);
  p.events.push({ ...event, kind, check: "Review", outcome: "Failed" });
  assert.equal(gates(p, t)["Checklist · Review"], false);
});
test("FR16 negative spending limits are invalid", () => {
  const p = seed();
  assert.throws(
    () =>
      reduce(p, { type: "budget", policy: { ...p.policy, monthly_inr: -1 } }),
    /nonnegative/,
  );
});

test("Sarvam check posts only a fixed synthetic operation with session CSRF", async (t) => {
  const service = http("/api");
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push([url, options]);
    if (url === "/api/auth")
      return Response.json({ csrf: "fixture-csrf", projects: [] });
    return Response.json({
      run_id: "fixture",
      status: "complete",
      reason: "validated_output",
      model: "sarvam-105b",
    });
  });
  await service.session();
  assert.throws(() => service.modelCheck("project test"), /Explicit Sarvam/);
  assert.throws(() => service.modelCheck("project test", "fake"), /Explicit Sarvam/);
  const result = await service.modelCheck("project test", "sarvam");
  assert.equal(result.status, "complete");
  assert.equal(calls[1][0], "/api/projects/project%20test/runs/check");
  assert.equal(calls[1][1].method, "POST");
  assert.equal(calls[1][1].headers["X-CSRF-Token"], "fixture-csrf");
  assert.deepEqual(JSON.parse(calls[1][1].body), { operation: "extraction", provider: "sarvam" });
  assert.equal(calls.length, 2);
});
test("calendar includes approved milestones and open commitments without quotes",()=>{
  const p=seed();
  p.artifacts=[{kind:"Milestone",id:"M1",approved:true,due:"2027-01-02",title:"Ship"}];
  p.commitments=[{id:"C1",due:"2027-01-03",status:"Open",source:"S1@1",quote:"private text"}];
  const text=ics(p);
  assert.match(text,/SUMMARY:milestone-M1 Ship/);
  assert.match(text,/SUMMARY:commitment-C1 Standup commitment/);
  assert.doesNotMatch(text,/private text/);
});

test("standup analysis sends a scoped line range, then explicit consent without raw text", async (t) => {
  const service = http("/api");
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    if (url === "/api/auth") return Response.json({ csrf: "fixture-csrf", projects: [] });
    calls.push({url, body:JSON.parse(options.body), csrf:options.headers["X-CSRF-Token"]});
    return Response.json({preview:"reviewed", lines:[], tokens:1400});
  });
  await service.session();
  const selection = {start:1, end:3, expected_version:2};
  const preview = await service.analyze("Project QA", "SU-1@2", selection);
  assert.deepEqual(calls,[{url:"/api/projects/Project%20QA/standups/SU-1%402/analysis",
    body:selection, csrf:"fixture-csrf"}]);
  await service.analyze("Project QA","SU-1@2",{...selection, consent:true, preview:preview.preview});
  assert.deepEqual(calls[1].body, {...selection,consent:true,preview:"reviewed"});
});

test("standup analysis distinguishes missing deployment from project errors", async (t) => {
  const service = http("/api");
  t.mock.method(globalThis,"fetch",async url=>url === "/api/auth"
    ? Response.json({csrf:"fixture-csrf",projects:[]})
    : Response.json({detail:"Not Found"},{status:404}));
  await service.session();
  await assert.rejects(service.analyze("qa","SU-1@1",{start:1,end:1,expected_version:1}), /activate-analysis.sh/);
});
