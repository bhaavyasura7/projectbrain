import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const require = createRequire(import.meta.url);
const root = path.resolve(import.meta.dirname, "../../..");

test("B32 VS Code read-only helper loads tasks and approved ADRs without write calls", async () => {
  const { fetchReadOnlySnapshot } = require(
    path.join(root, "adapters/vscode-readonly/extension.js"),
  );
  const realFetch = globalThis.fetch;
  const seen = [];
  globalThis.fetch = async (url, init) => {
    seen.push({ url, method: init?.method });
    return new Response(
      JSON.stringify({
        tasks: [{ id: "PB-1", title: "Verify auth", status: "In progress", date: "2026-12-28" }],
        artifacts: [
          { id: "ADR-1", kind: "ADR", title: "Postgres", revision: 2, approved: true, alternatives: "SQLite" },
          { id: "ADR-2", kind: "ADR", title: "Draft ADR", revision: 1, approved: false },
        ],
      }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    );
  };
  try {
    const view = await fetchReadOnlySnapshot("http://127.0.0.1:8000/", "proj-1");
    assert.deepEqual(seen, [{ url: "http://127.0.0.1:8000/projects/proj-1", method: "GET" }]);
    assert.equal(view.tasks.length, 1);
    assert.equal(view.adrs.length, 1);
    assert.equal(view.adrs[0].id, "ADR-1");
  } finally {
    globalThis.fetch = realFetch;
  }
});

test("B33 PWA manifest and read-only service worker exclude API and auth routes", () => {
  const manifest = JSON.parse(
    readFileSync(path.join(root, "apps/web/public/manifest.webmanifest"), "utf8"),
  );
  assert.equal(manifest.display, "standalone");
  assert.equal(manifest.start_url, "/workspace");

  const sw = readFileSync(path.join(root, "apps/web/public/sw.js"), "utf8");
  for (const prefix of ["/api/", "/auth", "/webhooks/", "/projects/"]) {
    assert.match(sw, new RegExp(prefix.replace("/", "\\/")));
  }
});

test("http client exposes live retention, reconciliation, export, and integration routes", async () => {
  const { http } = await import("../services/http.ts");
  const realFetch = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push({ url, method: init?.method || "GET", body: init?.body });
    if (String(url).endsWith("/calendar.ics")) return new Response("BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", { status: 200 });
    if (String(url).endsWith("/digest")) return new Response("ProjectBrain Digest\n", { status: 200 });
    return new Response(JSON.stringify({ ok: true, csrf: "tok", projects: [] }), { status: 200, headers: { "Content-Type": "application/json" } });
  };
  try {
    const client = http("/api");
    await client.reconcileRuns("p1", 120);
    await client.retentionPreview("p1");
    await client.bindGithub("p1", "acme/app");
    await client.syncGithub("p1", "https://github.com/acme/app", "tok-secret");
    await client.syncGithub("p1");
    await client.planeCheck("p1");
    await client.planeSync("p1", "PB-1", "ws");
    await client.planeReconcile("p1", "PB-1", true, "PL-1");
    await client.khojSearch("p1", "auth flow");
    const icsBlob = await client.calendarIcs("p1");
    const digest = await client.digestText("p1");
    assert.match(await icsBlob.text(), /BEGIN:VCALENDAR/);
    assert.match(digest, /ProjectBrain Digest/);
    assert.ok(calls.some((c) => c.url === "/api/projects/p1/runs/reconcile" && c.method === "POST"));
    assert.ok(calls.some((c) => c.url === "/api/projects/p1/retention/preview" && c.method === "POST"));
    assert.ok(calls.some((c) => c.url === "/api/projects/p1/integrations/github/bind" && c.body === JSON.stringify({ repository: "acme/app" })));
    assert.ok(calls.some((c) => c.url === "/api/projects/p1/integrations/github/sync" && c.body === JSON.stringify({ repository: "https://github.com/acme/app", token: "tok-secret" })));
    assert.ok(calls.some((c) => c.url === "/api/projects/p1/integrations/github/sync" && c.body === JSON.stringify({})));
    assert.ok(calls.some((c) => c.url === "/api/projects/p1/integrations/khoj/search?q=auth%20flow" && c.method === "GET"));
  } finally {
    globalThis.fetch = realFetch;
  }
});
