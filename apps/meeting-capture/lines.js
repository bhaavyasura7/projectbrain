// Retain the longest stable overlap of two rolling caption windows.
function mergeWindow(history, previous, next) {
  if (!next.length) return [];
  let keep = Math.min(previous.length, next.length);
  // Prefix matching keeps rolling logs linear even for repeated caption text.
  const window = [...next, null, ...previous.slice(-keep)];
  const prefix = new Uint32Array(window.length);
  for (let i = 1; i < window.length; i++) {
    let size = prefix[i - 1];
    while (size && window[size] !== window[i]) size = prefix[size - 1];
    prefix[i] = size + Number(window[size] === window[i]);
  }
  keep = prefix[window.length - 1];
  const tail = previous.at(-1);
  if (!keep && tail && next[0].startsWith(tail)) {
    history[history.length - 1] = next[0];
    keep = 1;
  } else if (
    keep === previous.length - 1 &&
    tail &&
    next[keep]?.startsWith(tail)
  ) {
    history[history.length - 1] = next[keep++];
  }
  history.push(...next.slice(keep));
  return next;
}
if (typeof module !== "undefined") module.exports = mergeWindow;
