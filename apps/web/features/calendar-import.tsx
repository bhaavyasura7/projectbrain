import { useEffect, useRef, useState } from "react";
import { calendarFile, calendarInput } from "../services/calendar-input";

export function CalendarImport({
  zone,
  disabled,
}: {
  zone: string;
  disabled: boolean;
}) {
  const [value, set] = useState("");
  const [notice, tell] = useState("");
  const [waiting, wait] = useState(false);
  const [reading, read] = useState(false);
  const cancel = useRef<() => void>(() => {});
  const epoch = useRef(0);
  useEffect(
    () => () => {
      epoch.current++;
      cancel.current();
    },
    [],
  );
  function preview(slots: string) {
    const count = JSON.parse(slots).length;
    if (!count) return;
    set(slots);
    tell(
      count +
        " busy intervals ready. Saving replaces all previously imported intervals.",
    );
  }
  function connect() {
    cancel.current();
    const id = crypto.randomUUID();
    const channel = new BroadcastChannel("pb-busy-" + id);
    wait(true);
    tell(
      "Finish in the Google Calendar window. Allow popups if it did not open.",
    );
    const timer = window.setTimeout(() => {
      cancel.current();
      tell("Connection expired. No availability was saved.");
    }, 180000);
    cancel.current = () => {
      clearTimeout(timer);
      channel.close();
      wait(false);
    };
    channel.onmessage = ({ data }) => {
      cancel.current();
      try {
        preview(calendarInput(JSON.stringify(data.slots)));
      } catch {
        tell("Invalid calendar response. Nothing was saved.");
      }
    };
    window.open(
      "/calendar-connect#" + id,
      "_blank",
      "noopener,noreferrer,popup,width=560,height=640",
    );
  }
  return (
    <fieldset className="calendar-import" disabled={disabled}>
      <legend>Replace my busy times · {zone}</legend>
      {process.env.NEXT_PUBLIC_GOOGLE_CALENDAR_CLIENT_ID ? (
        <button
          type="button"
          disabled={reading}
          onClick={() => {
            if (waiting) {
              cancel.current();
              tell("Connection cancelled.");
            } else connect();
          }}
        >
          {waiting
            ? "Cancel calendar connection"
            : "Read 14 days from Google Calendar"}
        </button>
      ) : (
        <small>
          Google sign-in needs a Calendar client ID. You can import an .ics
          export from Google Calendar, Outlook or Apple Calendar here.
        </small>
      )}
      <label>
        Import calendar file locally
        <input
          type="file"
          accept=".ics,text/calendar"
          disabled={waiting || reading}
          onChange={async (event) => {
            const file = event.target.files?.[0];
            if (!file) return;
            event.target.value = "";
            const ticket = ++epoch.current;
            read(true);
            set("");
            try {
              if (file.size > 2_000_000)
                throw Error("Choose a calendar smaller than 2 MB.");
              const text = await file.text();
              if (ticket === epoch.current)
                preview(JSON.stringify(calendarFile(text, zone)));
            } catch (error) {
              if (ticket === epoch.current) tell((error as Error).message);
            } finally {
              if (ticket === epoch.current) read(false);
            }
          }}
        />
      </label>
      <label>
        Review or paste start and end times
        <textarea
          required
          name="input"
          rows={4}
          spellCheck={false}
          readOnly={waiting || reading}
          value={value}
          onChange={(event) => {
            set(event.target.value);
            tell("");
          }}
          placeholder="Paste a JSON array of start and end timestamps"
        />
      </label>
      <p>
        Only start and end times are sent. Times without offsets use the project
        time zone. Enter [] to clear previous intervals.
      </p>
      {notice && <p role="status">{notice}</p>}
      <label className="check-item">
        <input
          type="checkbox"
          key={value}
          name="consent"
          required
          disabled={waiting || reading}
        />
        I consent to replacing my busy times for assignment planning.
      </label>
      <button
        className="primary"
        disabled={waiting || reading || !value.trim()}
      >
        Save busy times
      </button>
    </fieldset>
  );
}
