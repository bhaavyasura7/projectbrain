const field = (id) => document.getElementById(id);
let videoTest = false;
let tab,
  ready = false;
let sequence = 0;
async function run(op) {
  const ticket = ++sequence;
  try {
    if (op === "start") {
      if (!ready || !field("consent").checked) return;
      await chrome.scripting.executeScript({
        target: { tabId: tab.id },
        files: ["lines.js", "panels.js", "capture.js"],
      });
    }
    const destination =
      op === "start" && !videoTest ? destinations.get(field("destination").value) : undefined;
    if (destination) {
      const info = await chrome.tabs.sendMessage(
        destination.tabId, { channel: "pb-standup", op: "discover" }, { frameId: 0 },
      ).catch(() => null);
      if (!info || info.token !== destination.token) {
        field("status").textContent = "Pairing expired. Reopen Receive captions and select the new code.";
        return;
      }
    }
    const state = await chrome.tabs.sendMessage(
      tab.id,
      {
        op, destination, videoTest,
        detect: op === "start" && field("detect").checked,
        waitForCaptions: op === "start" && field("detect").checked,
      },
      { frameId: 0 },
    );
    field("detect").disabled = state.active || state.hasDraft;
    field("destination").disabled = state.active || state.hasDraft;
    ready = !state.active && !state.hasDraft;
    field("status").textContent = state.status;
    field("draft").value = state.text;
    field("draft").readOnly = state.active || !state.hasDraft;
    field("start").disabled = !ready || !field("consent").checked;
    field("stop").disabled = !state.active;
    field("clear").disabled = !state.hasDraft;
    field("save").disabled = field("copy").disabled =
      state.active || !state.text.trim();
    if (state.transferring) {
      for (let i = 0; i < 96; i++) {
        await new Promise((resolve) => setTimeout(resolve, 500));
        const fresh = await chrome.tabs.sendMessage(
          tab.id,
          { op: "status" },
          { frameId: 0 },
        );
        if (ticket !== sequence) return;
        field("status").textContent = fresh.status;
        if (!fresh.transferring) break;
      }
    }
    if (op === "start") window.close();
    if (op === "clear") {
      field("consent").checked = false;
      field("start").disabled = true;
    }
  } catch {
    if (op === "view") {
      ready = true;
      field("start").disabled = !field("consent").checked;
    }
    else
      field("status").textContent =
        "Cannot access this tab. Reopen on the meeting page.";
  }
}
field("consent").onchange = () =>
  (field("start").disabled = !ready || !field("consent").checked);
for (const op of ["start", "stop", "clear"]) field(op).onclick = () => run(op);
field("save").onclick = () => {
  const value = field("draft").value.trim();
  if (!value) return;
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([value], { type: "text/plain" }));
  link.download = "standup-" + new Date().toISOString().slice(0, 10) + ".txt";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};
chrome.tabs.query({ active: true, currentWindow: true }).then(([current]) => {
  tab = current;
  if (/^https:\/\//.test(tab.url)) {
    const page = new URL(tab.url);
    videoTest = ["www.youtube.com", "youtube.com"].includes(page.hostname) &&
      page.pathname === "/watch" && !!page.searchParams.get("v");
    if (videoTest) {
      field("instructions").textContent =
        "Play a public video with CC turned on. This 45-second test reads visible captions only. Nothing is sent to a workspace.";
      field("permission").textContent = "Test captions locally on this public video.";
      field("start").textContent = "Test captions";
      field("destination").parentElement.hidden = true;
      field("detect").parentElement.hidden = true;
      field("hint").hidden = field("transfer-note").hidden = true;
    } else discover();
    run("view");
  } else field("status").textContent = "Open an HTTPS meeting tab first.";
});

field("draft").oninput = async () => {
  const draft = field("draft").value;
  field("save").disabled = field("copy").disabled = !draft.trim();
  try {
    const result = await chrome.tabs.sendMessage(tab.id, { op: "edit", draft });
    if (draft === field("draft").value)
      field("status").textContent = result.saved
        ? "Edits held in this tab until discard or navigation."
        : "Edits unsaved. Export before closing.";
  } catch {
    field("status").textContent = "Edits unsaved. Export before closing.";
  }
};
field("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText(field("draft").value.trim());
    field("status").textContent =
      "Copied. Paste into a new ProjectBrain standup.";
  } catch {
    field("status").textContent =
      "Clipboard unavailable. Export the text file instead.";
  }
};

const destinations = new Map();
async function discover() {
  const tabs = await chrome.tabs.query({ currentWindow: true });
  for (const target of tabs) {
    if (target.id === tab.id) continue;
    try {
      const info = await chrome.tabs.sendMessage(
        target.id,
        { channel: "pb-standup", op: "discover" },
        { frameId: 0 },
      );
      if (!info?.token) continue;
      const option = document.createElement("option");
      option.value = info.token;
      option.textContent =
        "Send to " + info.label + " · " + info.token.slice(0, 6);
      destinations.set(info.token, { tabId: target.id, token: info.token });
      field("destination").append(option);
      field("hint").textContent =
        "Check the project and six-character code. Only the selected form receives the draft.";
    } catch {
      /* Other tabs have no receiver. */
    }
  }
}
