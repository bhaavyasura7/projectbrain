// Discard private event metadata before sending anything to the API.
export function calendarInput(text: string): string {
  const slots: unknown = JSON.parse(text);
  if (!Array.isArray(slots) || slots.length > 200) throw Error("Invalid list");
  return JSON.stringify(
    slots.map((slot) => {
      if (typeof slot?.start !== "string" || typeof slot?.end !== "string")
        throw Error("Missing timestamps");
      return { start: slot.start.trim(), end: slot.end.trim() };
    }),
  );
}

type Slot = { start: string; end: string };

function calendarTime(property: string, value: string, zone: string) {
  const tz = /;TZID=([^;]+)/i.exec(property)?.[1]?.replace(/^"|"$/g, "");
  if (tz && (tz !== zone || value.endsWith("Z")))
    throw Error(
      "Export in UTC or the project time zone. Other time zones cannot be inferred.",
    );
  const match = /^(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)(Z?))?$/.exec(value);
  if (!match) throw Error("Unsupported calendar time.");
  const [, y, m, d, h = "00", min = "00", sec = "00", utc = ""] = match;
  const local = y + "-" + m + "-" + d + "T" + h + ":" + min + ":" + sec;
  const parsed = Date.parse(local + "Z");
  if (
    !Number.isFinite(parsed) ||
    new Date(parsed).toISOString().slice(0, 19) !== local
  )
    throw Error("Invalid calendar date.");
  return local + utc;
}

// Parse locally. Never submit the file, event descriptions, guests or locations.
export function calendarFile(text: string, zone: string): Slot[] {
  const rows = text
    .trim()
    .replace(/\r?\n[ \t]/g, "")
    .split(/\r?\n/);
  if (rows[0] !== "BEGIN:VCALENDAR" || rows.at(-1) !== "END:VCALENDAR")
    throw Error("Choose an iCalendar file.");
  const slots: Slot[] = [];
  let event: Map<string, [string, string]> | undefined;
  let alarm = false;
  for (const row of rows) {
    if (row === "BEGIN:VEVENT") {
      if (event) throw Error("Invalid calendar event.");
      event = new Map();
      continue;
    }
    if (!event) continue;
    if (row === "BEGIN:VALARM") {
      alarm = true;
      continue;
    }
    if (row === "END:VALARM") {
      alarm = false;
      continue;
    }
    if (alarm) continue;
    if (row === "END:VEVENT") {
      const fields = event;
      event = undefined;
      if (
        fields.get("STATUS")?.[1] === "CANCELLED" ||
        fields.get("TRANSP")?.[1] === "TRANSPARENT"
      )
        continue;
      if (
        ["RRULE", "RDATE", "EXDATE", "RECURRENCE-ID"].some((k) => fields.has(k))
      )
        throw Error(
          "Recurring events require Google free/busy or a file with expanded occurrences.",
        );
      const from = fields.get("DTSTART"),
        to = fields.get("DTEND");
      if (!from || !to)
        throw Error("Every busy event must have a start and end.");
      const start = calendarTime(...from, zone),
        end = calendarTime(...to, zone);
      if (start.endsWith("Z") !== end.endsWith("Z") || start >= end)
        throw Error("Check calendar time zones and event duration.");
      slots.push({ start, end });
      if (slots.length > 200)
        throw Error("Choose a smaller export with up to 200 events.");
      continue;
    }
    const separator = row.indexOf(":");
    if (separator < 0) continue;
    const property = row.slice(0, separator);
    const name = property.split(";")[0].toUpperCase();
    if (
      [
        "DTSTART",
        "DTEND",
        "TRANSP",
        "STATUS",
        "RRULE",
        "RDATE",
        "EXDATE",
        "RECURRENCE-ID",
      ].includes(name)
    )
      event.set(name, [property, row.slice(separator + 1)]);
  }
  if (event || !slots.length)
    throw Error(
      "No complete busy schedule found. Existing availability is unchanged.",
    );
  return slots;
}

export async function googleBusy(
  token: string,
  now: Date,
  signal: AbortSignal,
): Promise<Slot[]> {
  const response = await fetch(
    "https://www.googleapis.com/calendar/v3/freeBusy",
    {
      method: "POST",
      credentials: "omit",
      cache: "no-store",
      redirect: "error",
      referrerPolicy: "no-referrer",
      signal,
      headers: {
        Authorization: "Bearer " + token,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        timeMin: now.toISOString(),
        timeMax: new Date(now.getTime() + 14 * 86400000).toISOString(),
        items: [{ id: "primary" }],
      }),
    },
  );
  if (!response.ok)
    throw Error("Google Calendar could not return availability.");
  const calendar = (await response.json())?.calendars?.primary;
  if (!calendar || calendar.errors?.length || !Array.isArray(calendar.busy))
    throw Error("Google did not return a complete schedule.");
  if (!calendar.busy.length)
    throw Error(
      "No busy times in the next 14 days. Existing availability is unchanged.",
    );
  const slots: Slot[] = JSON.parse(
    calendarInput(JSON.stringify(calendar.busy)),
  );
  if (slots.some(({ start, end }) => !(Date.parse(start) < Date.parse(end))))
    throw Error("Invalid Google Calendar interval.");
  return slots;
}
