import test from "node:test";
import assert from "node:assert/strict";
import { POST } from "../app/local-workspace/route.ts";

test("local workspace requires development and same-origin requests, returns only a session", async t => {
  process.env.PB_LOCAL_KEY="a".repeat(64);
  process.env.NEXT_PUBLIC_PB_LOCAL="1";
  const origin="http://localhost:3000";
  const request=(from=origin)=>new Request(origin+"/local-workspace",{
    method:"POST",headers:{host:"localhost:3000",origin:from}
  });
  process.env.NODE_ENV="production";
  assert.equal((await POST(request())).status,404);
  process.env.NODE_ENV="development";
  assert.equal((await POST(request("https://other.example"))).status,403);
  t.mock.method(globalThis,"fetch",async(url,options)=>{
    assert.equal(url,"http://127.0.0.1:8000/auth/local");
    assert.equal(options.headers["X-PB-Local-Key"],process.env.PB_LOCAL_KEY);
    return new Response(null,{status:303,headers:{"Set-Cookie":"pb_session=example; HttpOnly; Path=/"}});
  });
  const result=await POST(request());
  assert.equal(result.status,303);
  assert.equal(result.headers.get("location"),origin+"/workspace");
  assert.match(result.headers.get("set-cookie"),/HttpOnly/);
});

test("offline local login returns to recovery without issuing a session", async t => {
  process.env.NODE_ENV = "development";
  process.env.PB_LOCAL_KEY = "a".repeat(64);
  process.env.NEXT_PUBLIC_PB_LOCAL = "1";
  const origin = "http://localhost:3000";
  t.mock.method(globalThis, "fetch", async () => { throw new TypeError("offline"); });
  const result = await POST(new Request(origin + "/local-workspace", {
    method: "POST", headers: { host: "localhost:3000", origin },
  }));
  assert.equal(result.status, 303);
  assert.equal(result.headers.get("location"), origin + "/signin?local=unavailable");
  assert.equal(result.headers.has("set-cookie"), false);
});
