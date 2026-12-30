import type { Project } from "./contracts.ts";
import { latest, eligibility, remaining, open, forecast } from "./domain.ts";
export { ordered, forecast } from "./domain.ts";
export function allocate(input: Project) {
  const p = structuredClone(input);
  const pending = p.proposals.filter((q) => open(q) && q.patch.owner);
  for (const q of pending) {
    const m = p.members.find((m) => m.id === q.patch.owner),
      t = p.tasks.find((t) => t.id === q.task);
    if (m && t) m.reserved += t.hours || 0;
  }
  const weights = ["High", "Medium", "Low"];
  return forecast(p)
    .filter(
      (x) =>
        !x.task.owner &&
        x.task.status !== "Done" &&
        !pending.some((q) => q.task === x.task.id),
    )
    .sort(
      (a, b) =>
        weights.indexOf(a.task.priority) - weights.indexOf(b.task.priority),
    )
    .map(({ task: t, start, end, late }) => {
      const reason = !end
        ? "Unknown duration or predecessor"
        : late
          ? "Deadline precedes earliest finish"
          : "";
      const candidates = p.members
        .filter((m) => m.active && m.role !== "Observer")
        .map((m) => ({
          m,
          why:
            reason || eligibility(p, { ...t, start, date: t.date || end }, m),
          free: remaining(p, m),
        }))
        .sort((a, b) => b.free - a.free);
      const pick = candidates.find((c) => !c.why);
      if (pick) t.owner = pick.m.id;
      return {
        id: t.id,
        title: t.title,
        priority: t.priority,
        owner: t.owner,
        candidates,
        start,
        end,
      };
    });
}
export function ics(p: Project) {
  const safe = (s: string) =>
    s
      .replaceAll("\\", "\\\\")
      .replace(/[\r\n]+/g, "\\n")
      .replace(/[,;]/g, (x) => "\\" + x);
  const date = (s: string) => s.replaceAll("-", "");
  const stamp =
    new Date().toISOString().replace(/[-:]/g, "").slice(0, 15) + "Z";
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//ProjectBrain//Calendar//EN",
    ...[...p.tasks,
      ...latest(p.artifacts,true).filter(a=>a.kind==="Milestone").map(a=>({
        id:"milestone-"+a.id, title:a.title, date:a.due || "", status:"Milestone",criteria:a.id
      })),
      ...(p.commitments || []).filter(c=>c.status==="Open").map(c=>({
        id:"commitment-"+c.id, title:"Standup commitment", date:c.due, status:c.status, criteria:c.source
      }))
    ].filter(t=>/^\d{4}-\d{2}-\d{2}$/.test(t.date))
      .flatMap((t) => [
        "BEGIN:VEVENT",
        "UID:" + safe(t.id + "-" + p.id) + "@projectbrain.local",
        "DTSTAMP:" + stamp,
        "DTSTART;VALUE=DATE:" + date(t.date),
        "SUMMARY:" + safe(t.id + " " + t.title),
        "DESCRIPTION:" + safe(t.status + " · " + t.criteria),
        "END:VEVENT",
      ]),
    "END:VCALENDAR",
  ];
  return (
    lines
      .map((line) => {
        let size = 0;
        return [...line]
          .map((ch) => {
            size += new TextEncoder().encode(ch).length;
            if (size <= 75) return ch;
            size = new TextEncoder().encode(ch).length + 1;
            return "\r\n " + ch;
          })
          .join("");
      })
      .join("\r\n") + "\r\n"
  );
}
