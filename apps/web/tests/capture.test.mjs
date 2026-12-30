import test from "node:test";
import assert from "node:assert/strict";
import merge from "../../meeting-capture/lines.js";
import { segments, parseCaptions } from "../services/transcript.ts";

test("caption windows preserve speaker, corrections by extension and repeated utterances after silence", () => {
  const lines = [];
  let prior = [];
  for (const view of [
    ["A: Build"],
    ["A: Build PB-1"],
    ["A: Build PB-1", "B: OK"],
    ["B: OK"],
    ["B: OK"],
    [],
    ["B: OK"],
  ]) {
    prior = merge(lines, prior, view);
  }
  const parsed = segments(parseCaptions(lines.join("\n")));
  assert.deepEqual(
    parsed.map((x) => [x.speaker, x.body]),
    [
      ["A", "Build PB-1"],
      ["B", "OK"],
      ["B", "OK"],
    ],
  );
});

import vm from "node:vm";
import { readFileSync } from "node:fs";
test("capture waits for selection, stops on panel removal and discards draft", async () => {
  let listener,
    tick,
    ms = 0;
  class Element {
    style = {};
    isConnected = true;
    contains() {
      return false;
    }
    checkVisibility() {
      return true;
    }
    getBoundingClientRect() {
      return { left: 0, top: 0, width: 80, height: 15 };
    }
    remove() {
      this.isConnected = false;
    }
  }
  const events = {};
  const sent = [];
  const destination = { tabId: 12, token: "one-use" };
  const context = vm.createContext({
    performance: { now: () => ms },
    HTMLElement: Element,
    window: { addEventListener() {} },
    location: { href: "https://meeting.example.test" },
    chrome: {
      runtime: {
        id: "local",
        async sendMessage(packet) {
          sent.push(packet);
          return { received: true };
        },
        onMessage: {
          addListener(fn) {
            listener = fn;
          },
        },
      },
    },
    document: {
      createElement() {
        const e = new Element();
        e.remove();
        return e;
      },
      body: {
        append(...els) {
          els.forEach((e) => (e.isConnected = true));
        },
      },
      addEventListener(name, fn) {
        events[name] = fn;
      },
      removeEventListener(name) {
        delete events[name];
      },
    },
    setInterval(fn) {
      tick = fn;
      return 1;
    },
    clearInterval() {
      tick = null;
    },
  });
  for (const f of ["lines", "panels", "capture"])
    vm.runInContext(
      readFileSync(
        new URL("../../meeting-capture/" + f + ".js", import.meta.url),
        "utf8",
      ),
      context,
    );
  function send(op, draft, detect = false, waitForCaptions = false, videoTest = false) {
    let result;
    listener(
      { op, draft, destination, detect, waitForCaptions, videoTest },
      { id: "local" },
      (r) => (result = r),
    );
    return result;
  }
  assert.equal(send("start").status, "Selecting");
  const target = new Element();
  target.innerText = "Lee: PB-1";
  const click = { target, preventDefault() {}, stopImmediatePropagation() {} };
  events.click(click);
  assert.equal(send("view").text, "");
  events.click({ ...click, isTrusted: true });
  ms = 3000;
  assert.equal(send("edit", "ignored").saved, false);
  target.innerText += " in review";
  tick();
  assert.equal(send("view").text, "00:00:00 Lee: PB-1 in review");
  ms = 65000;
  target.innerText += "\nSam: OK";
  tick();
  const parsed = segments(send("view").text);
  assert.equal(parsed[1].start, "00:01:05");
  assert.equal(parsed[1].speaker, "Sam");
  target.remove();
  tick();
  assert.equal(send("view").active, false);
  assert.equal(tick, null);
  assert.equal(send("edit", "Lee: corrected").saved, true);
  assert.equal(send("view").text, "Lee: corrected");
  assert.equal(send("clear").text, "");
  assert.equal(send("edit", "discarded").saved, false);
  assert.equal(sent.length, 0);
  target.isConnected = true;
  target.innerText = "Lee: cancel this capture";
  send("start");
  events.click({ ...click, isTrusted: true });
  events.keydown({ key: "Escape", isTrusted: true });
  assert.equal(sent.length, 0);
  assert.equal(send("view").active, false);
  send("clear");
  target.innerText = "Lee: ready for review";
  send("start");
  events.click({ ...click, isTrusted: true });
  assert.equal(sent.length, 0);
  send("stop");
  send("stop");
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(sent.length, 1);
  assert.equal(sent[0].channel, "pb-transfer");
  assert.equal(sent[0].destination.token, destination.token);
  assert.equal(sent[0].text, "00:00:00 Lee: ready for review");
  assert.match(send("view").status, /Draft received/);
  send("clear");
  context.location.hostname = "teams.microsoft.com";
  context.location.href = "https://teams.microsoft.com/meeting";
  context.document.querySelectorAll = () => [target];
  target.querySelector = () => null;
  target.innerText = "Lee: PB-1 is blocked";
  assert.equal(send("start", undefined, true).status, "Capturing");
  target.innerText += " by data";
  tick();
  assert.equal(sent.length, 1);
  send("stop");
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(sent.length, 2);
  assert.equal(sent[1].text, "00:00:00 Lee: PB-1 is blocked by data");
  send("clear");
  context.document.querySelectorAll = () => [];
  assert.equal(send("start", undefined, true, true).status, "Waiting for captions");
  assert.equal(events.click, undefined);
  tick();
  context.document.querySelectorAll = () => [target];
  tick();
  assert.equal(send("view").status, "Capturing");
  target.innerText += "\n" + Array(400).fill("Speaker: update").join("\n");
  tick();
  tick();
  assert.equal(send("view").text.split("\n").length, 401);
  assert.equal(send("view").status, "Capturing");
  events.keydown({ key: "Escape", isTrusted: true });
  assert.equal(sent.length, 2);
  send("clear");
  context.document.querySelectorAll = () => [];
  send("start", undefined, true, true);
  ms += 121000;
  tick();
  assert.equal(send("view").active, false);
  assert.equal(tick, null);
  context.document.querySelectorAll = () => [target, target];
  assert.equal(send("start", undefined, true).status, "Selecting");
  assert.equal(send("view").text, "");
  send("stop");
  context.location = { hostname:"www.youtube.com", pathname:"/watch", href:"https://www.youtube.com/watch?v=test" };
  const player = new Element();
  player.innerText = "Never copy the player controls or page text";
  player.classList = { contains: () => true };
  target.innerText = "Daily standup";
  player.querySelectorAll = (selector) => {
    assert.match(selector, /caption-visual-line/);
    return [target];
  };
  context.document.querySelector = () => player;
  assert.equal(send("start", undefined, false, false, true).text, "");
  player.classList.contains = () => false;
  tick();
  assert.equal(send("view").text, "00:00:00 Daily standup");
  player.checkVisibility = () => false;
  ms += 46000;
  tick();
  assert.equal(send("view").active, false);
  assert.match(send("view").status, /Test complete/);
  assert.equal(sent.length, 2);
  send("clear");
  send("start", undefined, false, false, true);
  send("stop");
  assert.equal(sent.length, 2);
});

import captionPanel from "../../meeting-capture/panels.js";
test("automatic caption selection requires an allowed host and one visible non-editable surface", () => {
  const panel = { checkVisibility: () => true, querySelector: () => null };
  const root = { querySelectorAll: () => [panel] };
  for (const host of [
    "meet.google.com",
    "teams.microsoft.com",
    "teams.live.com",
    "us02web.zoom.us",
  ])
    assert.equal(captionPanel(host, root), panel);
  for (const host of [
    "meet.google.com.example.com",
    "fakezoom.us",
    "example.org",
  ])
    assert.equal(captionPanel(host, root), null);
  for (const nodes of [
    [],
    [panel, panel],
    [{ ...panel, checkVisibility: () => false }],
    [{ ...panel, querySelector: () => ({}) }],
  ])
    assert.equal(
      captionPanel("meet.google.com", { querySelectorAll: () => nodes }),
      null,
    );
});

test("review drafts preserve caption text, uncertain speakers and absent times", async () => {
  const { reviewDraft } = await import("../services/transcript.ts");
  const text = reviewDraft([
    { start: "00:00:00", end: "00:00:03", speaker: "Ravi", text: "రేపు PB-1 review" },
    { start: null, end: null, speaker: null, text: "Check again" },
  ]);
  assert.equal(text, "00:00:00 – 00:00:03 Ravi: రేపు PB-1 review\nUnknown: Check again");
  assert.equal(segments(text)[0].body, "రేపు PB-1 review");
  assert.throws(() => reviewDraft([]));
});
