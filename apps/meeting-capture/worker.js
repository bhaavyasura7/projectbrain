// Relay to the exact previously selected tab. No storage or network calls.
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (
    sender.id !== chrome.runtime.id ||
    !sender.tab ||
    sender.frameId !== 0 ||
    !sender.url?.startsWith("https://") ||
    msg.channel !== "pb-transfer"
  )
    return;
  const { destination, text } = msg;
  if (
    !Number.isInteger(destination?.tabId) ||
    !destination.token ||
    typeof text !== "string" ||
    !text.trim() ||
    text.length > 100000
  ) {
    reply({ received: false });
    return;
  }
  chrome.tabs
    .sendMessage(
      destination.tabId,
      {
        channel: "pb-standup",
        op: "deliver",
        token: destination.token,
        text,
      },
      { frameId: 0 },
    )
    .then(
      (response) => reply({
        received: response?.received === true,
        status: ["queued", "draft", "unconfirmed"].includes(response?.status)
          ? response.status : undefined,
      }),
      () => reply({ received: false }),
    );
  return true;
});
