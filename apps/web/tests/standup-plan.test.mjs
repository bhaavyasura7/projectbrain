import test from "node:test";
import assert from "node:assert/strict";
import { empty } from "./support/fixtures.ts";
import { blank } from "../services/domain.ts";
import { standupPlan, contextFor } from "../services/standup-plan.ts";

const quote = "Maya: PB-1 is blocked by missing test data.";
function sample() {
  const p = empty("QA");
  const t = {
    ...blank(p),
    id: "PB-1",
    title: "Prepare demo",
    status: "In progress",
    revision: 1,
  };
  p.tasks = [t];
  p.sources = [{ id: "SU", revision: 1, text: quote, consent: true }];
  const c = {
    id: "c",
    kind: "blocker",
    task: t.id,
    taskRevision: 1,
    status: "Pending review",
    quote,
    line: 1,
    start: 0,
    end: quote.length,
  };
  p.extractions = [{ source: "SU@1", stale: false, candidates: [c] }];
  const q = {
    id: "q",
    status: "Pending",
    task: t.id,
    expected: 1,
    patch: { status: "Blocked" },
    evidence: {
      candidateId: c.id,
      kind: c.kind,
      sourceKey: "SU",
      sourceRevision: 1,
      line: 1,
      start: 0,
      end: quote.length,
      quote,
    },
  };
  function approve() {
    p.proposals = [q];
    q.status = "Applied";
    c.status = "Stale";
    t.status = "Blocked";
    t.revision = 2;
  }
  const plan = (review) => contextFor(p, standupPlan(p)[0], review);
  return { p, t, c, q, approve, plan };
}

test("standup to reviewed proposal to follow-up to verification", () => {
  const { p, t, c, q, approve, plan } = sample();
  assert.equal(plan().step, "review");
  c.status = "Proposed";
  p.proposals = [q];
  assert.equal(plan().step, "proposal");
  assert.equal(t.status, "In progress");
  approve();
  assert.equal(plan().step, "ask");
  p.notes = [{ task: t.id, question: "Ready?" }];
  assert.equal(plan().step, "wait");
  p.notes[0].answer = "Ready";
  assert.equal(plan().step, "verify");
  p.policy.paused = true;
  assert.equal(plan().step, "paused");
});
test("stale recovery requires a single exact approved transition", () => {
  for (const mutate of [
    ({ t }) => t.revision++,
    ({ t }) => (t.status = "Backlog"),
    ({ q }) => (q.evidence.candidateId = "other"),
    ({ q }) => q.evidence.end--,
    ({ q }) => q.evidence.sourceRevision++,
    ({ q }) => (q.status = "Rejected"),
    ({ p }) => (p.sources[0].consent = false),
    ({ p }) => p.sources.push({ ...p.sources[0], revision: 2 }),
    ({ p }) => (p.sources[0].text = "changed"),
    ({ p }) => (p.members[0].role = "Observer"),
    ({ p }) => (p.extractions[0].stale = true),
  ]) {
    const data = sample();
    data.approve();
    mutate(data);
    assert.deepEqual(standupPlan(data.p), []);
  }
});
test("only same-project and same-line model suggestions can prefill follow-ups", () => {
  const { p, t, approve, plan } = sample();
  approve();
  const item = {
    task: t.id,
    quote,
    line: 1,
    kind: "blocker",
    question: "When will data arrive?",
  };
  const review = {
    source: "SU@1",
    actor: p.me,
    project: p.id,
    response: { items: [item] },
  };
  assert.equal(plan(review).investigation.question, item.question);
  for (const patch of [
    { project: "other" },
    { actor: "other" },
    { source: "SU@2" },
    { response: { items: [{ ...item, line: 2 }] } },
  ])
    assert.equal(plan({ ...review, ...patch }).investigation.aiDraft, false);
});
test("only verified availability supports delegation, conflicting facts take priority", () => {
  const { p, t, approve, plan } = sample();
  approve();
  p.allocationOptions = [
    {
      id: t.id,
      candidates: [
        { owner: "unknown", reason: "" },
        { owner: p.me, reason: "No hours" },
      ],
    },
  ];
  assert.equal(plan().step, "ask");
  p.allocationOptions[0].candidates[1].reason = "";
  assert.equal(plan().step, "delegate");
  p.memoryClaims = [
    {
      id: "m",
      subject: "Data",
      value: "unknown",
      status: "Contested",
      source: "SU@1",
      quote,
      line: 1,
    },
  ];
  assert.equal(plan().step, "conflict");
  p.memoryClaims[0].status = "Historical";
  assert.equal(plan().memory.length, 0);
});
test("dependency impact deduplicates shared work, stops at completed tasks and checks only the latest revision", () => {
  const { p, t, approve, plan } = sample();
  approve();
  const add = (id, deps, date, status = "Backlog") =>
    p.tasks.push({ ...t, id, deps, date, status });
  add("B", [t.id], "");
  add("C", [t.id], "2027-03-01");
  add("D", ["B", "C"], "2027-04-01");
  add("E", [t.id], "", "Done");
  add("F", ["E"], "2027-01-01");
  p.verification = [
    { task: t.id, revision: 1, checks: [{ label: "Old", passed: false }] },
  ];
  assert.deepEqual(
    plan().affected.map((t) => t.id),
    ["C", "D", "B"],
  );
  assert.equal(plan().checks, undefined);
});
