// Restrict automatic selection to a single visible, explicitly labelled caption surface.
function captionPanel(host, root) {
  const selectors = {
    "teams.microsoft.com":
      '[data-tid="closed-caption-container"],[data-tid="live-captions-container"]',
    "teams.cloud.microsoft":
      '[data-tid="closed-caption-container"],[data-tid="live-captions-container"]',
    "teams.live.com":
      '[data-tid="closed-caption-container"],[data-tid="live-captions-container"]',
    "meet.google.com": '[role="region"][aria-label="Captions" i]',
    "zoom.us": ".closed-caption-container,.caption-window",
  };
  const site = host.endsWith(".zoom.us") ? "zoom.us" : host;
  if (!Object.hasOwn(selectors, site)) return null;
  const named = [
    "Captions",
    "Live captions",
    "Closed captions",
    "Subtitles",
  ].map(
    (label) =>
      '[aria-label="' +
      label +
      '" i]:is([role="region"],[role="log"],[aria-live])',
  );
  const candidates = [
    ...root.querySelectorAll([selectors[site], ...named].join(",")),
  ].filter(
    (node) =>
      node !== root.body &&
      node !== root.documentElement &&
      node.checkVisibility?.({
        visibilityProperty: true,
        opacityProperty: true,
      }) &&
      !node.querySelector(
        'input,textarea,[contenteditable="true"],[role="textbox"]',
      ),
  );
  return candidates.length === 1 ? candidates[0] : null;
}
if (typeof module !== "undefined") module.exports = captionPanel;
