import test from "node:test";
import assert from "node:assert/strict";
import { captionVersion } from "../services/caption-transfer.ts";

const p = {
  id: "p", me: "a", members: [{ id: "a", role: "Owner", active: true }],
  version: 2, zone: "UTC", policy: { paused: false }, sources: [],
};
const c = {
  type: "meetings", queueExtraction: true,
  source: { id: "new", revision: 0, author: p.me, consent: true },
};
const resolve = (changes, command = c, active = true) =>
  captionVersion({ load: async () => ({ ...p, version: 5, ...changes }) }, p, command, () => active);

test("new consented transfers use current version after teammate edits", async () => {
  assert.equal(await resolve({}), 5);
});
test("automatic append stops on changed permissions, context or duplicate", async () => {
  for (const changes of [
    { id: "q" }, { me: "b" }, { zone: "Asia/Kolkata" }, { version: 1 },
    { members: [] }, { policy: { paused: true } }, { sources: [c.source] },
    { members: [{ id: "a", role: "Observer", active: true }] },
  ]) await assert.rejects(resolve(changes));
  await assert.rejects(resolve({}, c, false));
  for (const source of [{ revision: 1 }, { author: "b" }, { consent: false }])
    await assert.rejects(resolve({}, { ...c, source: { ...c.source, ...source } }));
  await assert.rejects(resolve({}, { ...c, type: "checkins" }));
  await assert.rejects(resolve({}, { ...c, queueExtraction: false }));
});
