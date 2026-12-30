import test from "node:test";
import assert from "node:assert/strict";
import { http } from "../services/http.ts";
import { ongoing, updateSessions } from "../services/meetings.ts";

test("meeting inventory drops draft contents, reconciles one session and removes deleted media", () => {
  const pending = { session: "s", state: "unconfirmed", host: "meet.google.com", created: "now" };
  assert.ok(ongoing(pending));
  const done = updateSessions([pending], { ...pending, state: "finished", segments: [{ text: "private" }] });
  assert.equal(done.length, 1);
  assert.equal(ongoing(done[0]), false);
  assert.ok(!JSON.stringify(done).includes("private"));
  assert.deepEqual(updateSessions(done, { ...pending, state: "deleted" }), []);
});

test("billable joins use scoped authenticated POST and never retry on failure", async (t) => {
  const api = http("/api");
  const fetch = t.mock.method(globalThis, "fetch", async (url) =>
    url.endsWith("/auth") ? Response.json({ csrf: "nonce" })
      : Response.json({ detail: "Provider result unavailable" }, { status: 503 }));
  await api.session();
  const input = { action: "join", consent: true, approve_cost: true,
    session: crypto.randomUUID(), url: "https://meet.google.com/abc-defg-hij?private=secret" };
  await assert.rejects(api.meetingAction("a/b", input), /Provider result unavailable/);
  assert.equal(fetch.mock.calls.length, 2);
  const [url, init] = fetch.mock.calls[1].arguments;
  assert.equal(url, "/api/projects/a%2Fb/meeting-sessions");
  assert.equal(init.method, "POST");
  assert.equal(init.headers["X-CSRF-Token"], "nonce");
  assert.deepEqual(JSON.parse(init.body), input);
});
