import test from "node:test";
import assert from "node:assert/strict";
import { projectChoice } from "../services/local-projects.ts";

test("local selection only restores accessible projects and keeps one reachable", () => {
  const projects = [{ id:"a" }, { id:"b" }];
  const pick = (selected, hidden) => projectChoice(projects, JSON.stringify({ selected, hidden }));
  assert.deepEqual(pick("b", ["a", "lost"]), { selected:"b", hidden:["a"] });
  assert.equal(pick("lost", ["a"]).selected, "b");
  assert.equal(pick("a", ["a"]).selected, "b");
  assert.deepEqual(pick("lost", ["a","b"]), { selected:"a", hidden:["b"] });
  assert.equal(projectChoice(projects, "{").selected, "a");
  assert.equal(projectChoice([], null).selected, undefined);
});
