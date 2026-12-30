import test from "node:test";
import assert from "node:assert/strict";
import { http } from "../services/http.ts";

test("project creation normalizes the Indian browser alias and preserves other zones", async t => {
  const api = http("/api");
  const sent = [];
  t.mock.method(globalThis, "fetch", async (path, request) => {
    if (path === "/api/auth") return Response.json({csrf:"local-test"});
    assert.equal(path, "/api/projects");
    assert.equal(request.headers["X-CSRF-Token"], "local-test");
    assert.ok(request.headers["Idempotency-Key"]);
    sent.push(JSON.parse(request.body).zone);
    return Response.json({id:"qa"});
  });
  await api.session();
  for (const zone of ["Asia/Calcutta","Asia/Kolkata","Europe/London","UTC"]) {
    assert.equal(await api.create("ProjectBrain QA",zone),"qa");
  }
  assert.deepEqual(sent,["Asia/Kolkata","Asia/Kolkata","Europe/London","UTC"]);
});

test("project creation distinguishes a rejected time zone from an invalid name", async t=>{
  const api=http("/api");
  const details=["Invalid time zone",[{loc:["body","name"],type:"string_too_long"}]];
  t.mock.method(globalThis,"fetch",async()=>Response.json({detail:details.shift()},{status:422}));
  await assert.rejects(api.create("QA","Unknown"),/Invalid time zone/);
  await assert.rejects(api.create("x".repeat(121),"UTC"),/120 characters/);
});
