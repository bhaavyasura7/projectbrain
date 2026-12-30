import test from "node:test";
import assert from "node:assert/strict";
import { empty } from "./support/fixtures.ts";
import { blockers, investigate } from "../services/blockers.ts";

const task = (id, status = "Blocked", deps = [], priority = "Medium") => ({
  id,
  status,
  deps,
  priority,
  revision: 1,
  date: "",
  owner: "",
});
function project() {
  const p = empty("QA");
  p.tasks = [
    task("PB-1"),
    task("PB-2"),
    task("PB-3", "Backlog", ["PB-2"]),
    task("PB-4", "Backlog", ["PB-2"]),
    task("PB-5", "Draft", ["PB-3", "PB-4"], "High"),
    task("PB-6", "Done", ["PB-1"]),
    task("PB-7", "Backlog", ["PB-6"]),
  ];
  p.sources = [
    {
      id: "SU-1",
      revision: 1,
      consent: true,
      text: "QA: PB-2 is blocked by test data.",
    },
  ];
  return p;
}
test("blockers rank transitive priority impact, deduplicate diamonds and stop at done tasks", () => {
  const p = project();
  const [first, second] = blockers(p);
  assert.equal(first.task.id, "PB-2");
  assert.deepEqual(
    first.affected.map((x) => x.id),
    ["PB-3", "PB-4", "PB-5"],
  );
  assert.deepEqual(second.affected, []);
  p.tasks[1].status = "In progress";
  assert.equal(investigate(p, "PB-2"), null);
});
test("agent uses an exact, current AI citation only for its owner and project", () => {
  const p = project();
  const item = {
    kind: "blocker",
    task: "PB-2",
    line: 1,
    quote: p.sources[0].text,
    question: "When can we get test data?",
  };
  const review = {
    project: p.id,
    actor: p.me,
    source: "SU-1@1",
    response: { items: [item] },
  };
  assert.equal(investigate(p, "PB-2", review).question, item.question);
  for (const patch of [
    { project: "foreign" },
    { actor: "foreign" },
    { source: "SU-1@2" },
    { response: { items: [{ ...item, quote: "invented" }] } },
  ])
    assert.equal(
      investigate(p, "PB-2", { ...review, ...patch }).aiDraft,
      false,
    );
  p.sources.push({ ...p.sources[0], revision: 2 });
  assert.equal(investigate(p, "PB-2", review).citations.length, 0);
  p.members[0].role = "Observer";
  assert.deepEqual(blockers(p), []);
  assert.equal(investigate(p, "PB-2", review), null);
});
test("a follow-up is suppressed after posting, then leads to verification when answered", () => {
  const p = project();
  const plan = () => investigate(p, "PB-2");
  assert.equal(plan().action, "ask");
  p.notes = [{ task: "PB-2", question: "Already asked" }];
  assert.equal(plan().action, "waiting");
  p.notes[0].answer = "Check the fixture";
  assert.equal(plan().action, "verify");
  assert.equal(p.tasks[1].status, "Blocked");
  p.policy.paused = true;
  assert.equal(plan().action, "paused");
});
test("conflicting claims, eligibility and active proposals constrain the next action", () => {
  const p = project();
  const plan = () => investigate(p, "PB-2");
  p.allocationOptions = [
    { id: "PB-2", candidates: [{ owner: p.me, reason: "Unavailable" }] },
  ];
  assert.equal(plan().action, "ask");
  p.allocationOptions[0].candidates[0].reason = "";
  assert.equal(plan().action, "delegate");
  p.memoryClaims = [
    {
      status: "Contested",
      source: "SU-1@1",
      line: 1,
      quote: p.sources[0].text,
    },
  ];
  assert.equal(plan().action, "conflict");
  assert.equal(investigate(p, "PB-1").conflict, false);
  p.proposals = [{ task: "PB-2", status: "Awaiting acceptance" }];
  assert.equal(plan().action, "review");
});
