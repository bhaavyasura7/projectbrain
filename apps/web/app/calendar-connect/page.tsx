"use client";

import { useEffect, useState } from "react";
import { googleBusy } from "../../services/calendar-input";

const scope = "https://www.googleapis.com/auth/calendar.freebusy";
const clientId = process.env.NEXT_PUBLIC_GOOGLE_CALENDAR_CLIENT_ID;

type TokenClient = { requestAccessToken: () => void };
type Identity = {
  accounts: {
    oauth2: {
      initTokenClient: (options: {
        client_id: string;
        scope: string;
        include_granted_scopes: boolean;
        callback: (result: { access_token?: string; error?: string }) => void;
        error_callback: () => void;
      }) => TokenClient;
    };
  };
};

// Keep Google's SDK and short-lived access token out of the workspace document.
export default function CalendarConnect() {
  const [client, setClient] = useState<TokenClient>();
  const [notice, tell] = useState("Preparing Google Calendar…");
  const [busy, wait] = useState(false);
  useEffect(() => {
    const id = location.hash.slice(1);
    if (!clientId || !/^[0-9a-f-]{36}$/.test(id)) {
      tell("Open this connection from ProjectBrain Settings.");
      return;
    }

    const channel = new BroadcastChannel("pb-busy-" + id);
    const controller = new AbortController();
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.referrerPolicy = "origin";
    const failed = () => {
      if (controller.signal.aborted) return;
      tell("Calendar access did not finish. Close this tab or retry.");
      wait(false);
    };
    script.onerror = failed;
    script.onload = () => {
      if (controller.signal.aborted) return;
      const sdk = (window as Window & { google?: Identity }).google;
      if (!sdk) return failed();
      setClient(
        sdk.accounts.oauth2.initTokenClient({
          client_id: clientId,
          scope,
          include_granted_scopes: false,
          error_callback: failed,
          callback: async (response) => {
            if (controller.signal.aborted) return;
            if (response.error || !response.access_token) return failed();
            try {
              const slots = await googleBusy(
                response.access_token,
                new Date(),
                AbortSignal.any([
                  controller.signal,
                  AbortSignal.timeout(15000),
                ]),
              );
              if (controller.signal.aborted) return;
              channel.postMessage({ slots });
              tell(
                "Return to the workspace to review the busy times before saving.",
              );
              setClient(undefined);
            } catch (e) {
              if (!controller.signal.aborted) {
                tell(e instanceof Error ? e.message : "Calendar unavailable.");
                wait(false);
              }
            }
          },
        }),
      );
      tell(
        "Choose a Google account to read the next 14 days of primary calendar availability.",
      );
    };
    document.head.append(script);
    return () => {
      controller.abort();
      channel.close();
      script.remove();
    };
  }, []);
  return (
    <main className="welcome access">
      <section className="panel">
        <h1>Calendar availability</h1>
        <p role="status">{notice}</p>
        <p>
          ProjectBrain requests busy times only. Event names, guests and
          locations stay private.
        </p>
        {client && (
          <button
            className="primary pill"
            disabled={busy}
            onClick={() => {
              wait(true);
              client.requestAccessToken();
            }}
          >
            Choose Google account
          </button>
        )}
        <button onClick={() => window.close()}>Close</button>
      </section>
    </main>
  );
}
