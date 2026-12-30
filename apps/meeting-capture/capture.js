if (!globalThis.pbCaptionListener) {
  globalThis.pbCaptionListener = true;
  let lines = [],
    stamps = [],
    edited = null,
    destination = null,
    generation = 0,
    waiting = false,
    videoTest = false,
    started,
    lastText,
    previous = [],
    panel,
    target,
    interval,
    url,
    level,
    status = "Ready";
  const badge = document.createElement("button");
  badge.style.cssText =
    "position:fixed;top:12px;left:12px;z-index:2147483647;background:#332566;color:white;padding:12px;border:2px solid white;border-radius:10px;font:15px system-ui;cursor:pointer";
  const frame = document.createElement("div");
  frame.style.cssText =
    "position:fixed;pointer-events:none;outline:3px solid #a17cff;z-index:2147483646";
  function highlight() {
    if (!target) return;
    const r = target.getBoundingClientRect();
    Object.assign(frame.style, {
      left: r.left + "px",
      top: r.top + "px",
      width: r.width + "px",
      height: r.height + "px",
    });
  }
  function move(e) {
    if (!e.isTrusted || e.target === badge) return;
    target = e.target;
    for (
      let i = 0;
      i < level &&
      target.parentElement &&
      target.parentElement !== document.body;
      i++
    )
      target = target.parentElement;
    highlight();
  }
  function key(e) {
    if (!e.isTrusted) return;
    if (e.key === "Escape") stop("Cancelled. Captions remain in this tab.");
    else if (!waiting && !panel && ["ArrowUp", "ArrowDown"].includes(e.key)) {
      e.preventDefault();
      e.stopPropagation();
      level = Math.max(0, Math.min(8, level + (e.key === "ArrowUp" ? 1 : -1)));
      badge.textContent =
        "Move pointer to highlight captions · level " +
        level +
        " · click panel to start · Esc cancels";
    }
  }
  function transcript() {
    return edited ?? lines.map((line, i) => stamps[i] + " " + line).join("\n");
  }
  function stop(reason = "Stopped") {
    const selected = destination;
    destination = null;
    const current = generation;
    waiting = false;
    clearInterval(interval);
    document.removeEventListener("pointermove", move, true);
    document.removeEventListener("click", pick, true);
    document.removeEventListener("keydown", key, true);
    frame.remove();
    badge.remove();
    panel = target = null;
    previous = [];
    lastText = undefined;
    status = reason;
    if (selected && lines.length && reason === "Stopped") {
      status = "Transferring captions…";
      const failed =
        "Transfer failed. Keep this tab open and copy or export the draft.";
      chrome.runtime
        .sendMessage({
          channel: "pb-transfer",
          destination: selected,
          text: transcript(),
        })
        .then((result) => {
          if (current !== generation) return;
          if (!result?.received) status = failed;
          else if (result.status === "queued")
            status = "Transcript saved. Extraction queued. Review suggestions in Approvals.";
          else if (result.status === "draft")
            status = "Draft received. Review and save it in ProjectBrain.";
          else if (result.status === "unconfirmed")
            status = "Save unconfirmed. Keep this tab open and check Source history before retrying.";
          else status = "Draft received by ProjectBrain. Check the workspace for save status.";
        })
        .catch(() => {
          if (current === generation) status = failed;
        });
    }
  }
  function videoCaptions(player) {
    if (player.classList.contains("ad-showing") || player.classList.contains("ad-interrupting"))
      return "";
    return Array.from(player.querySelectorAll(".ytp-caption-window-container .caption-visual-line"))
      .filter((line) => line.checkVisibility({ visibilityProperty: true, opacityProperty: true }))
      .map((line) => line.innerText.trim()).join("\n");
  }
  function sample() {
    if (
      !badge.isConnected ||
      location.href !== url ||
      !panel.isConnected ||
      panel.contains(badge)
    )
      return stop("Page changed. Review saved lines.");
    if (videoTest && performance.now() - started >= 45000)
      return stop(lines.length ? "Test complete · " + lines.length + " caption lines captured locally."
        : "No captions detected. Check that CC is available and enabled.");
    if (
      !panel.checkVisibility({
        visibilityProperty: true,
        opacityProperty: true,
      })
    ) {
      previous = [];
      lastText = undefined;
      return;
    }
    highlight();
    const text = videoTest ? videoCaptions(panel) : panel.innerText;
    if (text === lastText) return;
    if (typeof text !== "string" || text.length > 100000)
      return stop("Panel too large. Export the captured lines before restarting.");
    lastText = text;
    const visible = text.split(/\r?\n/).map((x) => x.trim()).filter(Boolean);
    // A growing log can contain the whole call. Compare its stable prefix
    // directly instead of scanning thousands of suffixes on every update.
    if (previous.length > 0 && visible.length >= previous.length &&
        previous.every((line, index) => line === visible[index])) {
      lines.push(...visible.slice(previous.length));
      previous = visible;
    } else {
      previous = mergeWindow(lines, previous, visible);
    }
    const elapsed = Math.floor((performance.now() - started) / 1000);
    const stamp = new Date(elapsed * 1000).toISOString().slice(11, 19);
    while (stamps.length < lines.length) stamps.push(stamp);
    if (lines.length > 5000 || transcript().length > 100000)
      return stop("Transfer limit exceeded. Export the full draft and import it in smaller parts.");
    badge.textContent =
      "ProjectBrain capturing · " + lines.length + " lines · click to stop";
  }
  function pick(e) {
    if (!e.isTrusted || e.target === badge) return;
    e.stopImmediatePropagation();
    e.preventDefault();
    move(e);
    if (
      !target ||
      target === document.body ||
      target.contains(badge) ||
      !(target instanceof HTMLElement)
    )
      return;
    begin(target);
  }
  // While waiting, normal meeting controls (including Show captions) stay usable.
  function waitForPanel() {
    waiting = true;
    status = "Waiting for captions";
    badge.textContent = "Waiting for captions · enable them in the call · Esc cancels";
    const deadline = performance.now() + 120000;
    interval = setInterval(() => {
      if (location.href !== url || !badge.isConnected)
        return stop("Page changed. Start again in the meeting.");
      if (performance.now() >= deadline)
        return stop("No unique caption panel found. Try manual selection.");
      const node = captionPanel(location.hostname, document);
      if (node instanceof HTMLElement && !node.contains(badge)) begin(node);
    }, 500);
  }
  function begin(node) {
    if (waiting) clearInterval(interval);
    waiting = false;
    panel = target = node;
    document.removeEventListener("pointermove", move, true);
    document.removeEventListener("click", pick, true);
    started = performance.now();
    status = "Capturing";
    interval = setInterval(sample, 400);
    sample();
  }
  badge.onclick = (event) => {
    if (!event.isTrusted) return;
    if (panel) sample();
    if (badge.isConnected) stop();
  };
  window.addEventListener("pagehide", () => {
    generation++;
    stop("Page closed");
    lines = [];
    stamps = [];
    edited = null;
  });
  chrome.runtime.onMessage.addListener(
    (
      { op, draft, channel, detect, waitForCaptions, videoTest: test, destination: selected },
      sender,
      respond,
    ) => {
      if (sender.id !== chrome.runtime.id || channel) return;
      if (op === "start" && !lines.length && !badge.isConnected) {
        const youtube = ["www.youtube.com", "youtube.com"].includes(location.hostname);
        if (youtube !== (test === true) || (youtube && location.pathname !== "/watch")) {
          respond({ status: "Page changed. Reopen the extension.", text: "", active: false, hasDraft: false });
          return;
        }
        videoTest = youtube;
        generation++;
        destination = videoTest ? null : selected || null;
        status = "Selecting";
        level = 0;
        url = location.href;
        badge.textContent =
          "Point at captions · ↑ expands selection · ↓ shrinks · click panel to start · Esc cancels";
        document.body.append(badge, frame);
        document.addEventListener("keydown", key, true);
        const candidate = detect && captionPanel(location.hostname, document);
        if (videoTest) {
          const player = document.querySelector("#movie_player");
          if (player instanceof HTMLElement && !player.contains(badge)) begin(player);
          else stop("Video player unavailable. Open a YouTube watch page.");
        } else if (candidate instanceof HTMLElement && !candidate.contains(badge)) {
          begin(candidate);
        } else if (detect && waitForCaptions) {
          waitForPanel();
        } else {
          document.addEventListener("pointermove", move, true);
          document.addEventListener("click", pick, true);
          if (detect) badge.textContent =
            "No unique caption panel · click captions to select manually · Esc cancels";
        }
      }
      if (op === "stop") {
        if (panel) sample();
        if (badge.isConnected) stop();
      }
      if (op === "clear") {
        generation++;
        stop("Ready");
        lines = [];
        stamps = [];
        edited = null;
      }
      if (op === "edit") {
        const saved =
          !badge.isConnected &&
          lines.length > 0 &&
          typeof draft === "string" &&
          draft.length <= 100000;
        if (saved) edited = draft;
        respond({ saved });
        return;
      }
      const transferring = status === "Transferring captions…";
      if (op === "status") {
        respond({ status, transferring });
        return;
      }
      const text = transcript();
      respond({
        transferring,
        status,
        text,
        hasDraft: lines.length > 0,
        active: badge.isConnected,
      });
    },
  );
}
