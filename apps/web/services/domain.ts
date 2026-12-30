import type { Task, Project, Member, Artifact, Proposal } from "./contracts.ts";
export const uid = () => crypto.randomUUID();
export const now = () => new Date().toISOString();
export const day = (zone = "Asia/Kolkata") =>
  new Intl.DateTimeFormat("sv-SE", { timeZone: zone }).format(new Date());
export function shift(date: string, n: number) {
  return new Date(Date.parse(date) + 86400000 * n).toISOString().slice(0, 10);
}
export function working(date: string, n: number) {
  while (n > 0) {
    date = shift(date, 1);
    if (![0, 6].includes(new Date(date).getUTCDay())) n--;
  }
  return date;
}
export function latest(all: Artifact[], approved = false) {
  return [
    ...new Map(
      all.filter((a) => !approved || a.approved).map((a) => [a.id, a]),
    ).values(),
  ];
}
export const current = (p: Project) =>
  p.members.find((m) => m.id === p.me && m.active)!;
export const lead = (p: Project) =>
  ["Owner", "Lead"].includes(current(p)?.role);
export const ref = (a: Artifact) => a.id + "@" + a.revision;
export function validate(tasks: Task[]) {
  const seen = new Set<string>();
  function visit(id: string, path: string[]) {
    if (path.includes(id))
      throw Error("Dependency cycle: " + [...path, id].join(" → "));
    if (seen.has(id)) return;
    const t = tasks.find((x) => x.id === id);
    if (!t) throw Error("Unknown dependency " + id);
    if (
      !t.title.trim() ||
      (t.hours !== null && t.hours <= 0) ||
      (t.start && t.date && t.start > t.date)
    )
      throw Error("Check title, estimate and date order");
    t.deps.forEach((d) => visit(d, [...path, id]));
    seen.add(id);
  }
  tasks.forEach((t) => visit(t.id, []));
}
export function eligibility(p: Project, t: Task, m: Member) {
  if (!m.active || !m.consent || !m.verified || m.role === "Observer")
    return "No reviewed availability";
  if (!t.hours) return "Unknown estimate";
  if (
    (t.start || day(p.zone)) < m.from ||
    (t.date || t.start || day(p.zone)) > m.to ||
    m.to < day(p.zone)
  )
    return "Outside availability";
  const split = (s: string) =>
    s
      .toLowerCase()
      .split(",")
      .map((x) => x.trim())
      .filter(Boolean);
  const missing = split(t.skills).filter((s) => !split(m.skills).includes(s));
  if (missing.length) return "Missing " + missing.join(", ");
  const left = remaining(p, m, t.id);
  if (left < t.hours) return left + " h available · needs " + t.hours + " h";
  return "";
}
export const remaining = (p: Project, m: Member, exclude = "") =>
  m.hours -
  m.reserved -
  p.tasks
    .filter((t) => t.id !== exclude && t.owner === m.id && t.status !== "Done")
    .reduce((n, t) => n + (t.hours || 0), 0);
export function downstream(tasks: Task[], id: string) {
  const list = [id];
  for (const d of list)
    for (const t of tasks)
      if (t.deps.includes(d) && !list.includes(t.id)) list.push(t.id);
  return list.slice(1);
}
export function schedule(tasks: Task[], id: string, date: string) {
  validate(tasks);
  const dates: Record<string, string> = { [id]: date };
  const finish = (key: string): string => {
    if (key in dates) return dates[key];
    const t = tasks.find((x) => x.id === key)!;
    const prev = t.deps.map(finish);
    if (!t.hours || prev.includes("") || (!prev.length && !t.start))
      return (dates[key] = "");
    const start = [t.start, ...prev.map((d) => working(d, 1))].sort().pop()!;
    return (dates[key] = working(start, Math.ceil(t.hours / 8) - 1));
  };
  return downstream(tasks, id).map((key) => ({ id: key, date: finish(key) }));
}
export function gates(p: Project, t: Task): Record<string, boolean> {
  if (p.verification) {
    const current = p.verification.find(
      (v) => v.task === t.id && v.revision === t.revision,
    );
    return current?.checks.length
      ? Object.fromEntries(current.checks.map((c) => [c.label, c.passed]))
      : { "Current evidence": false };
  }
  const scope = t.requirementRevision
    ? p.artifacts.find(
        (a) =>
          a.id === t.requirement &&
          a.revision === t.requirementRevision &&
          a.approved,
      )
    : latest(p.artifacts, true).find((a) => a.id === t.requirement);
  const def = latest(p.artifacts, true)
    .filter((a) => a.kind === "Definition of done")
    .at(-1);
  const events = p.events.filter(
    (e) =>
      e.task === t.id &&
      (e.revision === t.revision ||
        (t.status === "Done" && e.revision === t.revision - 1)) &&
      e.scope === (scope ? ref(scope) : ""),
  );
  const head = events
    .filter(
      (e) => ["Commit", "PR merged", "PR open"].includes(e.kind) && e.commit,
    )
    .at(-1)?.commit;
  const ci = events.filter((e) => e.kind === "CI").at(-1);
  const same = events.filter((e) => e.commit === ci?.commit);
  const exception =
    def &&
    events.at(-1)?.kind === "Exception " + ref(def) &&
    events.at(-1)?.outcome === "Approved";
  const testResults = same.filter((e) => e.kind === "QA");
  const criteria = scope?.body.split("\n").filter(Boolean) || [];
  const checks = Object.fromEntries(
    criteria.map((line) => {
      const result = testResults
        .filter((e) => e.criterion === line || (!e.criterion && !e.commit))
        .at(-1);
      return [
        "QA · " + line,
        !!result &&
          result.outcome === "Passed" &&
          (!result.test ||
            latest(p.artifacts, true).some(
              (a) => ref(a) === result.test && a.links.includes(result.scope),
            )),
      ];
    }),
  );
  if (exception)
    return { "Approved scope": !!scope, "Documented exception": true };
  return {
    "Approved scope": !!scope,
    CI: ci?.outcome === "Passed" && (!head || head === ci.commit),
    QA: criteria.length > 0 && Object.values(checks).every(Boolean),
    ...checks,
    ...(def
      ? Object.fromEntries(
          def.body
            .split("\n")
            .filter((x) => x.trim())
            .map((line) => [
              "Checklist · " + line,
              same
                .filter(
                  (e) =>
                    e.kind === "Checklist " + ref(def) &&
                    (e.check === line ||
                      (!e.check && !e.commit && !def.body.includes("\n"))),
                )
                .at(-1)?.outcome === "Passed",
            ]),
        )
      : { "Definition of done": false }),
  };
}
export function ordered(tasks: Task[]) {
  validate(tasks);
  const result: Task[] = [],
    seen = new Set<string>(),
    index = new Map(tasks.map((t) => [t.id, t]));
  function visit(t: Task) {
    if (seen.has(t.id)) return;
    t.deps.forEach((d) => visit(index.get(d)!));
    result.push(t);
    seen.add(t.id);
  }
  tasks.forEach(visit);
  return result;
}
export function forecast(p: Project) {
  const finish = new Map<string, string>();
  return ordered(p.tasks).map((t) => {
    const prev = t.deps.map((d) => finish.get(d) || "");
    const ready = t.start || day(p.zone);
    let start = prev.includes("")
      ? ""
      : [ready, ...prev.map((d) => working(d, 1))].sort().at(-1)!;
    if (start && [0, 6].includes(new Date(start).getUTCDay()))
      start = working(start, 1);
    const end =
      t.status === "Done"
        ? t.date
        : start && t.hours
          ? working(start, Math.ceil(t.hours / 8) - 1)
          : "";
    finish.set(t.id, end);
    return { task: t, start, end, late: !!end && !!t.date && end > t.date };
  });
}
export function risks(p: Project) {
  if (p.findings) return p.findings;
  const finishes = new Map(forecast(p).map((x) => [x.task.id, x.end]));
  const today = day(p.zone);
  return [
    ...p.tasks.flatMap((t) =>
      t.status === "Done"
        ? Object.values(gates(p, t)).every(Boolean)
          ? []
          : ["Completion evidence stale · " + t.id + " " + t.title]
        : [
            ...(t.status === "Blocked" ? ["Confirmed blocker"] : []),
            ...(t.date && t.date < today ? ["Overdue"] : []),
            ...(!t.date || !t.hours ? ["Schedule unknown"] : []),
            ...(p.events
              .filter(
                (e) =>
                  e.task === t.id &&
                  e.revision === t.revision &&
                  e.kind === "CI",
              )
              .at(-1)?.outcome === "Failed"
              ? ["Failed CI"]
              : []),
          ].map((s) => s + " · " + t.id + " " + t.title),
    ),
    ...latest(p.artifacts, true)
      .filter(
        (a) => !a.resolved && ["Commitment", "Milestone"].includes(a.kind),
      )
      .map((a) => {
        const tasks = p.tasks.filter((t) =>
          a.links.some(
            (l) =>
              l.startsWith(t.id + "@") || l.startsWith(t.requirement + "@"),
          ),
        );
        const state = !a.due
          ? "Unknown date"
          : a.due < today
            ? "Overdue"
            : a.kind === "Commitment"
              ? a.at.slice(0, 10) < shift(today, -7)
                ? "Stale"
                : "Open"
              : !tasks.length ||
                  tasks.some((t) => !finishes.get(t.id) || !t.date)
                ? "Schedule unknown"
                : tasks.some(
                      (t) => t.date > a.due! || finishes.get(t.id)! > a.due!,
                    )
                  ? "At risk"
                  : "Target " + a.due;
        return a.kind + " · " + state + " · " + a.title + " · " + ref(a);
      }),
    ...(p.notes
      ?.filter((n) => !n.answer)
      .map((n) => "Lead input · " + n.task + " " + n.question) || []),
    ...p.proposals
      .filter((q) => open(q) && q.patch.status === "Blocked")
      .map((q) => "Unconfirmed blocker · " + q.task + " " + q.id.slice(0, 6)),
    ...p.proposals
      .filter(open)
      .map((a) => a.status + " · " + a.id.slice(0, 6) + " " + a.title),
  ];
}
export const open = (q: Proposal) =>
  ["Pending", "Needs clarification", "Awaiting acceptance"].includes(q.status);
export function report(p: Project) {
  if (p.currentReport !== undefined) return p.currentReport;
  return [
    p.name + " · revision " + p.version,
    "Last event: " + (p.events.at(-1)?.at || "unknown"),
    "Assumption: 8 h weekdays. Missing estimates remain unknown.",
    ...["Draft", "Backlog", "In progress", "In review", "Blocked", "Done"].map(
      (s) => s + " " + p.tasks.filter((t) => t.status === s).length,
    ),
    ...risks(p),
    ...p.tasks
      .filter((t) => t.status !== "Done")
      .map(
        (t) =>
          t.id +
          " unresolved: " +
          (Object.entries(gates(p, t))
            .filter(([, ok]) => !ok)
            .map(([k]) => k)
            .join(", ") || "human review"),
      ),
    "Sources: " +
      [
        ...p.sources.map(refSource),
        ...p.events.map((e) => e.id),
        ...latest(p.artifacts, true).map(ref),
      ].join(", "),
  ].join("\n");
}
export const refSource = (s: { id: string; revision: number }) =>
  s.id + "@" + s.revision;
export const blank = (p: Project): Task => ({
  id:
    "PB-" +
    (1 +
      Math.max(
        0,
        ...[
          ...p.history,
          ...p.tasks,
          ...(p.scopePlans || []).flatMap((q) => q.items),
          ...p.proposals
            .filter((q) => q.patch.title)
            .map((q) => ({ id: q.task })),
        ].map((t) => +t.id.split("-")[1] || 0),
      )),
  title: "",
  criteria: "",
  skills: "",
  labels: "",
  hours: null,
  priority: "Medium",
  status: "Draft",
  start: "",
  date: "",
  owner: "",
  deps: [],
  requirement: "",
  revision: 0,
});
