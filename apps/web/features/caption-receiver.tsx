import { useEffect, useRef, useState } from "react";

export function CaptionReceiver({
  project,
  canQueue,
  receive,
}: {
  project: string;

  canQueue: boolean;
  receive: (text: string, automatic: boolean) => Promise<boolean | undefined>;
}) {
  const [automatic, optIn] = useState(false);
  const [supported, setSupported] = useState(false);
  const [extension, setExtension] = useState("");
  useEffect(() => {
    if (!["http://localhost:3000", "http://127.0.0.1:3000"].includes(location.origin) ||
        !["/workspace", "/signin"].includes(location.pathname.replace(/\/$/, ""))) return;
    setSupported(true);
    const ready = (event: Event) => {
      const version = (event as CustomEvent).detail;
      if (typeof version === "string" && /^\d+\.\d+\.\d+$/.test(version))
        setExtension(version);
    };
    const check = () => {
      setExtension("");
      document.dispatchEvent(new Event("pb-caption-check"));
    };
    document.addEventListener("pb-caption-ready", ready);
    window.addEventListener("focus", check);
    check();
    return () => {
      document.removeEventListener("pb-caption-ready", ready);
      window.removeEventListener("focus", check);
    };
  }, []);
  const node = useRef<HTMLDivElement>(null);
  const [pair, setPair] = useState<{
    token: string;
    until: number;
    automatic: boolean;
  }>();
  const [expired, setExpired] = useState(false);
  useEffect(() => {
    const el = node.current;
    if (!pair || !el) return;
    const expire = () => {
      setPair(undefined);
      setExpired(true);
    };
    const timer = setTimeout(expire, Math.max(0, pair.until - Date.now()));
    const accept = (event: Event) => {
      const text = (event as CustomEvent).detail;
      if (
        !event.cancelable ||
        el.dataset.pbReceiver !== pair.token ||
        Date.now() >= pair.until ||
        typeof text !== "string" ||
        !text.trim() ||
        text.length > 100000
      )
        return;
      delete el.dataset.pbReceiver;
      event.preventDefault();
      setPair(undefined);
      const automatic = pair.automatic && canQueue;
      // Keep the original node even after React closes the form.
      const receipt = (detail: "queued" | "draft" | "unconfirmed") =>
        el.dispatchEvent(new CustomEvent("pb-standup-receipt-" + pair.token, { detail }));
      void receive(text, automatic).then(
        (saved) => receipt(!automatic ? "draft" : saved ? "queued" : "unconfirmed"),
        () => receipt("unconfirmed"),
      );
    };
    el.addEventListener("pb-standup-draft", accept);
    return () => {
      clearTimeout(timer);
      el.removeEventListener("pb-standup-draft", accept);
    };
  }, [pair, receive, canQueue]);
  if (!supported) return null;
  const label = project;
  return (
    <div
      ref={node}
      className="subcard"
      data-pb-receipts="1"
      data-pb-receiver={pair?.token}
      data-until={pair?.until}
      data-project={
        pair
          ? label +
            (pair.automatic && canQueue ? " · Save and queue" : " · Draft")
          : undefined
      }
    >
      <div className="between">
        <strong>Browser captions</strong>
        <small role="status">{extension ? "Extension connected · " + extension : "Extension not detected"}</small>
      </div>
      {!extension && (
        <details>
          <summary>Set up Chrome or Edge</summary>
          <ol>
            <li><a href="/projectbrain-captions.zip" download>Download Caption Capture</a> and unzip it.</li>
            <li>Open <code>chrome://extensions</code> or <code>edge://extensions</code>.
              Enable Developer mode and choose Load unpacked.</li>
            <li>Select the folder containing manifest.json. Refresh this workspace in that browser before pairing.</li>
          </ol>
          <small>Already installed? Reload the extension and refresh this page. The in-app browser cannot run Chrome extensions.</small>
        </details>
      )}
      {pair ? (
        <>
          <strong role="status">
            {label} · {pair.token.slice(0, 6)}
          </strong>
          <p>
            Leave this form open. In the meeting extension, select the matching
            code before capture. This code expires in four hours.
            {pair.automatic && canQueue
              ? " Press Stop in the extension to save and queue the transcript for review."
              : " Press Stop in the extension to send a draft here."}
          </p>
          <button type="button" onClick={() => setPair(undefined)}>
            Cancel transfer
          </button>
        </>
      ) : (
        <>
          {canQueue && (
            <label className="check-item">
              <input
                type="checkbox"
                checked={automatic}
                onChange={(event) => optIn(event.target.checked)}
              />
              I have participant consent to save captions in {project} and queue
              extraction automatically when I press Stop. Task changes still
              need review.
            </label>
          )}
          <button
            type="button"
            onClick={() => {
              setExpired(false);
              setPair({
                token: crypto.randomUUID(),
                automatic: canQueue && automatic,
                until: Date.now() + 4 * 60 * 60 * 1000,
              });
            }}
          >
            Receive captions
          </button>
          <small>
            {expired
              ? "Code expired. Generate a new code to reconnect."
              : "Use the ProjectBrain extension in the same browser window on localhost or 127.0.0.1, port 3000."}
          </small>
        </>
      )}
    </div>
  );
}
