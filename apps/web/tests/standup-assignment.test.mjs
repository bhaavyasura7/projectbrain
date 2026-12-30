import test from "node:test";
import assert from "node:assert/strict";
import { assignmentCommand, assignmentSuggestion } from "../services/standup-assignment.ts";

function fixture() {
  const p = {
    standupAssignments: true,
    policy: { paused: false },
    members: [{ id: "bob", name: "Bob Li", active: true, role: "Developer" }],
    allocationOptions: [{ id: "PB-8", candidates: [{ owner: "bob", reason: "" }] }],
  };
  const item = {
    task: { id: "PB-8", start: "2027-01-02", date: "2027-01-06", revision: 1 },
    candidate: { id: "c", speaker: "Bob", quote: "Bob: I will implement PB-8.",
      actions: ["commit"], reviewHash: "h", taskRevision: 1 },
  };
  return { p, item };
}

test("speaker suggestion requires a unique person and a first person commitment", () => {
  const { p, item } = fixture();
  assert.equal(assignmentSuggestion(p, item).suggested, "bob");
  assert.equal(assignmentCommand(p, item, "bob", false), undefined);
  assert.equal(assignmentCommand(p, item, "bob", true).proposeAssignment, true);
  assert.equal(assignmentCommand(p, item, "other", true), undefined);
  item.candidate.quote = "Bob: Rita will implement PB-8";
  assert.equal(assignmentSuggestion(p, item).suggested, "");
  item.candidate.quote = "Bob: నేను చేస్తాను";
  assert.equal(assignmentSuggestion(p, item).suggested, "bob");
  p.members.push({ ...p.members[0], id: "other", name: "Bob Raj" });
  assert.equal(assignmentSuggestion(p, item).suggested, "");
});

test("calendar conflict, stale tasks, paused automation and mismatched dates block proposals", () => {
  const { p, item } = fixture();
  const blocked = () => assert.equal(assignmentCommand(p, item, "bob", true), undefined);
  item.candidate.due = "2027-01-05";
  blocked();
  item.candidate.due = item.task.date;
  item.candidate.condition = "if QA passes";
  blocked();
  item.candidate.condition = "";
  p.policy.paused = true;
  blocked();
  p.policy.paused = false;
  item.task.revision++;
  blocked();
  item.task.revision--;
  p.allocationOptions[0].candidates[0].reason = "Calendar conflict";
  assert.equal(assignmentSuggestion(p, item).reason, "Calendar conflict");
  blocked();
});

test("confirmed work uses the existing review and keeps its owner", () => {
  const { p, item } = fixture();
  p.commitments = [{ id: "c", owner: "bob", due: item.task.date, status: "Open" }];
  item.candidate.actions = ["resolve"];
  assert.deepEqual(assignmentCommand(p, item, "bob", true),
    { type: "delegations", id: "PB-8", owner: "bob", commitment: "c" });
});

test("a previous API or a non-lead cannot submit the combined command", () => {
  const { p, item } = fixture();
  delete p.standupAssignments;
  assert.equal(assignmentCommand(p, item, "bob", true), undefined);
  p.standupAssignments = false;
  assert.equal(assignmentCommand(p, item, "bob", true), undefined);
});
