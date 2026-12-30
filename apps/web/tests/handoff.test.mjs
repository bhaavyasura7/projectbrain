import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { readFileSync } from "node:fs";

const version = JSON.parse(readFileSync(new URL("../../meeting-capture/manifest.json", import.meta.url), "utf8")).version;

function listener(file, globals) {
  let callback;
  const runtime = {
    id: "pb",
    getManifest: () => ({ version: version }),
    onMessage: {
      addListener(fn) {
        callback = fn;
      },
    },
  };
  vm.runInNewContext(
    readFileSync(
      new URL("../../meeting-capture/" + file + ".js", import.meta.url),
      "utf8",
    ),
    { CustomEvent, chrome: { runtime, tabs: globals.tabs }, ...globals },
  );
  return (data, from = { id: "pb" }) =>
    new Promise((resolve) => {
      if (callback(data, from, resolve) !== true) resolve(undefined);
    });
}
function workspace() {
  const location = { origin: "http://localhost:3000", pathname: "/workspace" };
  const node = new EventTarget();
  node.dataset = {
    pbReceiver: "abc",
    project: "Test",
    until: String(Date.now() + 100000),
  };
  const document = Object.assign(new EventTarget(), { querySelector: () => node });
  const send = listener("receiver", { location, document, setTimeout, clearTimeout });
  return { location, node, document, send };
}
const discover = { channel: "pb-standup", op: "discover" };
const message = {
  channel: "pb-standup",
  op: "deliver",
  text: "00:00:12 Lee: hello",
  token: "abc",
};
const sender = {
  id: "pb",
  url: "https://meet.example.test/",
  tab: { id: 3 },
  frameId: 0,
};

test("draft relay uses only selected workspace and exact one-use code", async () => {
  const { node, send } = workspace();
  let draft;
  node.addEventListener("pb-standup-draft", (e) => {
    draft = e.detail;
    delete node.dataset.pbReceiver;
    e.preventDefault();
  });
  assert.equal((await send(discover)).label, "Test");
  const relay = listener("worker", {
    tabs: {
      sendMessage: async (id, payload, opts) => {
        assert.equal(id, 9);
        assert.equal(opts.frameId, 0);
        return send(payload);
      },
    },
  });
  const packet = {
    channel: "pb-transfer",
    destination: { tabId: 9, token: "abc" },
    text: message.text,
  };
  assert.equal(await relay(packet, { ...sender, frameId: 1 }), undefined);
  assert.equal(
    (await relay({ ...packet, text: "x".repeat(100001) }, sender)).received,
    false,
  );
  assert.equal((await relay(packet, sender)).received, true);
  assert.equal(draft, message.text);
  assert.equal((await relay(packet, sender)).received, false);
});
test("closed, expired, mismatched and unacknowledged forms fail closed", async () => {
  const { location, document, node, send } = workspace();
  assert.equal(await send(message, { id: "other" }), undefined);
  assert.equal((await send(message)).received, false);
  assert.equal(await send({ ...message, token: "wrong" }), null);
  location.origin = "http://localhost:5000";
  assert.equal(await send(message), null);
  location.origin = "http://127.0.0.1:3000";
  location.pathname = "/";
  assert.equal(await send(message), null);
  location.pathname = "/signin";
  node.dataset.until = "1";
  assert.equal(await send(message), null);
  document.querySelector = () => null;
  assert.equal(await send(message), null);
});

test("transfer waits for a matching receipt and forwards only a status", async () => {
  for (const status of ["queued", "draft", "unconfirmed"]) {
    const { node, send } = workspace();
    node.dataset.pbReceipts = "1";
    node.addEventListener("pb-standup-draft", (e) => {
      e.preventDefault();
      delete node.dataset.pbReceiver;
      queueMicrotask(() => {
        node.dispatchEvent(new CustomEvent("pb-standup-receipt-other", { detail: "queued" }));
        node.dispatchEvent(new CustomEvent("pb-standup-receipt-abc", { detail: message.text }));
        node.dispatchEvent(new CustomEvent("pb-standup-receipt-abc", { detail: status }));
      });
    });
    const relay = listener("worker", { tabs: { sendMessage: (_, payload) => send(payload) } });
    const result = await relay({
      channel: "pb-transfer", destination: { tabId: 9, token: "abc" }, text: message.text,
    }, sender);
    assert.deepEqual({ ...result }, { received: true, status });
  }
});

test("local extension detection exposes only the version and keeps pairing available", async () => {
  const { document, send } = workspace();
  let detail;
  document.addEventListener("pb-caption-ready", e => { detail = e.detail; });
  document.dispatchEvent(new Event("pb-caption-check"));
  assert.equal(detail, version);
  assert.equal((await send(discover)).token, "abc");
});
