import test from "node:test";
import assert from "node:assert/strict";
import { empty } from "./support/fixtures.ts";
import { blank } from "../services/domain.ts";
import { searchBrief, planTask } from "../services/brief.ts";
import { POST } from "../app/api/brief/route.ts";

function sample() {
  const p = empty("Demo");
  p.tasks = [
    { ...blank(p), id: "PB-10", title: "Payments", status: "Blocked" },
    { ...blank(p), id: "PB-1", title: "Checkout", deps: ["PB-10"] },
  ];
  return p;
}
test("task IDs are exact and do not invoke embeddings", async () => {
  const p = sample();
  const result = await searchBrief(p, "What’s blocking PB-1?", async () => {
    throw Error();
  });
  assert.equal(result.mode, "keyword");
  assert.deepEqual(
    result.hits.map((h) => h.key),
    ["PB-1"],
  );
  assert.deepEqual((await searchBrief(p, "PB-11")).hits, []);
});
test("semantic matches, invalid vectors, paused policy and batch limits", async () => {
  const p = sample();
  const embed = async () => [
    [1, 0],
    [0, 1],
    [3, 0],
  ];
  assert.equal((await searchBrief(p, "purchase", embed)).hits[0].key, "PB-1");
  for (const bad of [
    [],
    [[1], [1], [0]],
    [[1], [1], [1, 2]],
    [[NaN], [1], [1]],
  ]) {
    const r = await searchBrief(p, "Payments", async () => bad);
    assert.equal(r.mode, "offline");
    assert.equal(r.hits.length, 1);
  }
  p.policy.paused = true;
  assert.equal((await searchBrief(p, "purchase", embed)).mode, "paused");
  p.policy.paused = false;
  p.tasks = Array(65).fill(p.tasks[0]);
  assert.equal((await searchBrief(p, "purchase", embed)).mode, "limit");
});
test("corrected, contested or unconsented evidence is never embedded", async () => {
  const p = sample();
  p.sources = [{ id: "SU", revision: 1, text: "quote", consent: true }];
  p.memoryClaims = [
    {
      source: "SU@1",
      line: 1,
      quote: "quote",
      subject: "Secret",
      value: "detail",
      status: "Current",
    },
  ];
  assert.equal((await searchBrief(p, "Secret")).hits.length, 1);
  for (const change of [
    () => (p.memoryClaims[0].status = "Contested"),
    () => {
      p.memoryClaims[0].status = "Current";
      p.sources[0].consent = false;
    },
    () => {
      p.sources[0].consent = true;
      p.sources.push({ ...p.sources[0], revision: 2 });
    },
  ]) {
    change();
    let sent;
    await searchBrief(p, "topic", async (input) => {
      sent = input;
      return [];
    });
    assert.doesNotMatch(sent.join(" "), /Secret/);
  }
});
test("investigate upstream blockers once, stop at completed work, ignore stale checks", () => {
  const p = sample();
  const [root, task] = p.tasks;
  p.verification = [
    { task: root.id, revision: 99, checks: [{ passed: false }] },
  ];
  root.deps = [task.id];
  const plan = planTask(p, task);
  assert.equal(plan.focus, root);
  assert.deepEqual(plan.pending, [root]);
  assert.equal(plan.checks, undefined);
  root.status = "Done";
  assert.deepEqual(planTask(p, task).pending, []);
  task.deps = ["missing"];
  assert.equal(planTask(p, task).action, "missing");
});
test("route rejects cross-origin, invalid CSRF, other actors, stale projects and observers before embedding", async (t) => {
  const p = sample(),
    origin = "http://localhost:3000";
  process.env.PROJECTBRAIN_API_ORIGIN = "http://localhost:8000";
  process.env.PB_LOCAL_EMBED = "1";
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push([url, options]);
    if (url.endsWith("/auth"))
      return Response.json({ projects: [{ id: p.id }], csrf: "token" });
    if (url.endsWith("/api/embed"))
      return Response.json({ embeddings: [[1], [1], [1]] });
    return Response.json(p);
  });
  const post = (patch = {}, csrf = "token", from = origin) =>
    POST({
      nextUrl: { origin },
      cookies: { get: () => ({ value: "session" }) },
      headers: new Headers({
        origin: from,
        "content-type": "application/json",
        "x-csrf-token": csrf,
      }),
      signal: new AbortController().signal,
      json: async () => ({
        project: p.id,
        actor: p.me,
        version: p.version,
        query: "payment",
        ...patch,
      }),
    });
  assert.equal((await post({}, "token", "https://other.example")).status, 403);
  assert.equal((await post({}, "wrong")).status, 403);
  assert.equal((await post({ project: "another" })).status, 403);
  assert.equal((await post({ actor: "another" })).status, 409);
  assert.equal((await post({ version: 87 })).status, 409);
  p.members[0].role = "Observer";
  assert.equal((await post()).status, 403);
  assert.ok(!calls.some(([url]) => url.endsWith("/api/embed")));
  p.members[0].role = "Owner";
  const result = await post();
  assert.equal((await result.json()).mode, "hybrid");
  assert.equal(calls.at(-1)[0], "http://127.0.0.1:11434/api/embed");
  assert.equal(calls.at(-1)[1].headers.cookie, undefined);
});
test("search by applied blocker cause respects consent and closed blockers", async () => {
  const p = sample();
  const quote = "PB-10 needs inventory";
  p.sources = [{ id: "SU", revision: 2, consent: true, text: quote }];
  p.proposals = [
    {
      task: "PB-10",
      status: "Applied",
      evidence: {
        kind: "blocker",
        sourceKey: "SU",
        sourceRevision: 2,
        line: 1,
        quote,
      },
    },
  ];
  const lookup = async () =>
    (await searchBrief(p, "inventory")).hits.map((h) => h.key);
  assert.deepEqual(await lookup(), ["PB-10"]);
  p.sources[0].consent = false;
  assert.deepEqual(await lookup(), []);
  p.sources[0].consent = true;
  p.tasks[0].status = "Done";
  assert.deepEqual(await lookup(), []);
});

import { persistentSearch } from "../services/vector-search.ts";
test("persistent search reuses documents but embeds each new question", async () => {
  const cached = {},
    batches = [];
  const embed = async (input) => {
    batches.push(input);
    return input.map(() => [1]);
  };
  const store = async ({ documents, additions }) => {
    for (const key in additions) cached[key] = 1;
    return Object.fromEntries(
      documents.filter((k) => k in cached).map((k) => [k, cached[k]]),
    );
  };
  await persistentSearch(["first", "A", "B"], embed, store);
  assert.deepEqual(
    (await persistentSearch(["second", "B", "C"], embed, store)).similarities,
    [1, 1],
  );
  assert.deepEqual(batches, [["first"], ["A", "B"], ["second"], ["C"]]);
  await assert.rejects(
    persistentSearch(["third", "X"], embed, async () => ({})),
  );
});

import { followUps } from "../services/brief.ts";
test("follow-ups respect pause, existing conversations, role and the ten-item cap", () => {
  const p = sample();
  p.tasks = Array.from({ length: 15 }, (_, i) => ({
    ...p.tasks[0],
    id: "PB-" + i,
  }));
  p.notes = [
    { task: "PB-1", question: "Open" },
    { task: "PB-2", question: "Answered", answer: "Fixed" },
  ];
  p.proposals = [{ task: "PB-3", status: "Needs clarification" }];
  const result = followUps(p);
  assert.equal(result.eligible, 12);
  assert.equal(result.batch.length, 10);
  assert.ok(
    !result.batch.some((r) => ["PB-1", "PB-2", "PB-3"].includes(r.task.id)),
  );
  p.policy.paused = true;
  assert.equal(followUps(p).eligible, 0);
  p.policy.paused = false;
  p.members[0].role = "Observer";
  assert.equal(followUps(p).total, 0);
});

import { http } from "../services/http.ts";
test("only a stale read-only brief renews the session once, never a hosted answer", async (t) => {
  const api = http("/api");
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push(url);
    if (url === "/api/auth")
      return Response.json({ csrf: "renewed", projects: [] });
    if (url === "/api/brief" && options.headers["X-CSRF-Token"] === "renewed")
      return Response.json({ hits: [], mode: "keyword" });
    return Response.json({ code: "stale_session" }, { status: 403 });
  });
  const response = await api.brief(
    "p",
    "me",
    1,
    "q",
    new AbortController().signal,
  );
  assert.equal(response.mode, "keyword");
  await assert.rejects(api.answer("p", { consent: true }), /Permission denied/);
  assert.deepEqual(calls, [
    "/api/brief",
    "/api/auth",
    "/api/brief",
    "/api/projects/p/brief/answer",
  ]);
});
