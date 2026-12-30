// Only a local ProjectBrain workspace can receive a draft. Never target a frame.
function receiver() {
  if (
    !["http://localhost:3000", "http://127.0.0.1:3000"].includes(
      location.origin,
    ) ||
    !["/workspace", "/workspace/", "/signin", "/signin/"].includes(
      location.pathname,
    )
  )
    return null;
  const node = document.querySelector("[data-pb-receiver]");
  if (
    !node ||
    !node.dataset.pbReceiver ||
    Number(node.dataset.until) <= Date.now()
  )
    return null;
  return node;
}
// A local readiness check reveals only the installed version. It never
// consumes the one-time destination or sends any meeting content.
if (["http://localhost:3000", "http://127.0.0.1:3000"].includes(location.origin) &&
    ["/workspace", "/signin"].includes(location.pathname.replace(/\/$/, ""))) {
  document.addEventListener("pb-caption-check", () => {
    document.dispatchEvent(new CustomEvent("pb-caption-ready", {
      detail: chrome.runtime.getManifest().version,
    }));
  });
}
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (sender.id !== chrome.runtime.id || msg.channel !== "pb-standup") return;
  const node = receiver();
  if (!node) return reply(null);
  if (msg.op === "discover")
    return reply({
      token: node.dataset.pbReceiver,
      label: node.dataset.project,
    });
  if (
    msg.op !== "deliver" ||
    node.dataset.pbReceiver !== msg.token ||
    typeof msg.text !== "string" ||
    !msg.text.trim() ||
    msg.text.length > 100000
  )
    return reply(null);
  // Dispatch synchronously. Only a listening blank form acknowledges receipt.
  const event = new CustomEvent("pb-standup-draft", {
    detail: msg.text,
    cancelable: true,
  });
  if (node.dataset.pbReceipts !== "1")
    return reply({ received: !node.dispatchEvent(event) });
  const name = "pb-standup-receipt-" + msg.token;
  function finish(result) {
    clearTimeout(timer);
    node.removeEventListener(name, onReceipt);
    reply(result);
  }
  function onReceipt({ detail }) {
    if (["queued", "draft", "unconfirmed"].includes(detail))
      finish({ received: true, status: detail });
  }
  const timer = setTimeout(
    () => finish({ received: true, status: "unconfirmed" }), 45000,
  );
  node.addEventListener(name, onReceipt);
  if (node.dispatchEvent(event)) {
    finish({ received: false });
    return;
  }
  return true;
});
