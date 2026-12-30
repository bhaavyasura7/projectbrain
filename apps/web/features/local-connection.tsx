import { useEffect, useState } from "react";

export function localProfile(base: string) {
  return base === "/api" && process.env.NODE_ENV === "development" &&
    process.env.NEXT_PUBLIC_PB_LOCAL === "1";
}

// Probe public readiness only. Opening a profile always needs a user gesture.
export function LocalConnection({ retry }: { retry?: () => void }) {
  const [state, setState] = useState<"checking" | "offline" | "ready">("checking");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    setFailed(new URLSearchParams(location.search).get("local") === "unavailable");
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function probe() {
      let ready = false;
      try {
        const response = await fetch("/api/health/ready", {
          cache: "no-store",
          credentials: "omit",
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(4000)]),
        });
        ready = response.ok && (await response.json()).status === "ready";
      } catch {
        // The local proxy can return HTML or close the connection during startup.
      }
      if (controller.signal.aborted) return;
      setState(ready ? "ready" : "offline");
      if (!ready) timer = setTimeout(probe, 5000);
    }
    void probe();
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, []);
  return (
    <>
      <div aria-live="polite">
        {state === "checking" && <p>Checking the local API…</p>}
        {state === "offline" && (
          <div className="subcard">
            <strong>Waiting for the local API</strong>
            <p>Start Docker Desktop and run this from the project folder. This page checks again every five seconds.</p>
            <code>bash scripts/activate-analysis.sh</code>
          </div>
        )}
        {state === "ready" && (
          <p>{failed
            ? "The API is ready. If opening fails again, check the local profile settings in both services."
            : "The local API and database are ready."}</p>
        )}
      </div>
      <div className="row">
        {retry && <button type="button" onClick={retry}>Retry session</button>}
        <form action="/local-workspace" method="post">
          <button className="primary pill" type="submit" disabled={state === "offline"}>
            Open workspace
          </button>
        </form>
      </div>
    </>
  );
}
