import type { Project } from "./contracts.ts";
import { shift } from "./domain.ts";
export function segments(text: string) {
  return text
    .split(/\r?\n/)
    .map((quote, line) => {
      const match = quote.match(
        /^\s*(?:(\d{1,2}:\d\d(?::\d\d)?)(?:\s*[–-]\s*(\d{1,2}:\d\d(?::\d\d)?))?\s+)?(?:([^:]{1,50}):\s*)?(.*)$/,
      );
      return {
        quote: quote.trim(),
        line: line + 1,
        start: match?.[1] || "",
        end: match?.[2] || "",
        speaker: match?.[3]?.trim() || "",
        body: match?.[4] || "",
      };
    })
    .filter((x) => x.quote);
}
export function parseCaptions(text: string) {
  if (!text.includes("-->")) return text;
  return text
    .replace(/\r/g, "")
    .split(/\n\s*\n/)
    .flatMap((block) => {
      const lines = block.split("\n"),
        i = lines.findIndex((x) => x.includes("-->"));
      if (i < 0) return [];
      const [start, end] = lines[i].match(/(?:\d\d:)?\d\d:\d\d/g) || [];
      if (!start || !end) return [];
      const body = lines
        .slice(i + 1)
        .join(" ")
        .replace(/^<v ([^>]+)>/, "$1: ")
        .replace(/<\/v>/g, "");
      return [start + " – " + end + " " + body];
    })
    .join("\n");
}
export function speakerId(p: Project, label: string) {
  const hits = p.members.filter(
    (m) =>
      m.active &&
      [m.name, m.name.split(" ")[0]].some(
        (x) => x.toLowerCase() === label.toLowerCase(),
      ),
  );
  return hits.length === 1 ? hits[0].id : "";
}
export function dueDate(text: string, date: string) {
  const exact = text.match(/\b\d{4}-\d\d-\d\d\b/)?.[0];
  if (exact)
    return Number.isFinite(Date.parse(exact)) && shift(exact, 0) === exact
      ? exact
      : "";
  if (/\btomorrow\b/i.test(text)) return shift(date, 1);
  if (/\btoday\b/i.test(text)) return date;
  const days = [
    "sunday",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
  ];
  const d = days.findIndex((x) => text.toLowerCase().includes(x));
  return d < 0
    ? ""
    : shift(date, (7 + d - new Date(date).getUTCDay()) % 7 || 7);
}

export type DraftSegment = {
  start: string | null;
  end: string | null;
  speaker: string | null;
  text: string;
};

export function reviewDraft(rows: DraftSegment[]) {
  if (!rows.length) throw Error("No segments to review");
  return rows.map(({ start, end, speaker, text }) => {
    const timing = start ? start + (end ? " – " + end : "") + " " : "";
    return timing + (speaker || "Unknown") + ": " + text;
  }).join("\n");
}
