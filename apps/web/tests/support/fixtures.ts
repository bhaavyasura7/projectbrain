import type { Project, Task, Role, Proposal } from "../../services/contracts.ts";
import { day, shift, now, uid, blank } from "../../services/domain.ts";
export function empty(name: string, zone = "Asia/Kolkata"): Project {
  const me = uid();
  return {
    id: uid(),
    name,
    zone,
    version: 1,
    me,
    members: [
      {
        id: me,
        name: "Likhith Rao",
        role: "Owner",
        skills: "Product, Design",
        hours: 40,
        reserved: 8,
        from: shift(day(zone), -10),
        to: shift(day(zone), 30),
        verified: true,
        active: true,
        revision: 1,
        consent: true,
      },
    ],
    profiles: [],
    tasks: [],
    history: [],
    events: [],
    audit: [],
    runs: [],
    agenda: [],
    artifacts: [],
    invitations: [],
    read: [],
    sources: [],
    reports: [],
    proposals: [],
    policy: {
      paused: false,
      monthly_inr: 0,
      calls: 20,
      tokens: 20000,
      runCalls: 2,
      runTokens: 2000,
      retention: 30,
    },
  };
}
export function proposal(
  t: Task,
  patch: Partial<Task>,
  reason: string,
  title: string,
  source = "",
  quote = "",
): Proposal {
  return {
    id: uid(),
    title,
    task: t.id,
    expected: t.revision,
    patch,
    reason,
    source,
    quote,
    revision: 1,
    hash: uid(),
    expires: shift(day(), 7),
    status: "Pending",
  };
}
export function seed() {
  const p = empty("Atlas Mobile"),
    today = day(),
    d = (i: number) => shift(today, i);
  ["Ananya Shah", "Rohan Mehta", "Priya Nair", "Kabir Das"].forEach((name, i) =>
    p.members.push({
      ...p.members[0],
      id: uid(),
      name,
      role: (["Lead", "Developer", "QA", "Observer"] as Role[])[i],
      skills: ["Design, React", "API, React", "QA", ""][i],
    }),
  );
  p.artifacts = [
    "Requirement",
    "ADR",
    "Test case",
    "Definition of done",
    "Milestone",
    "Document",
  ].map((kind, i) => ({
    id: ["REQ-1", "ADR-1", "TC-1", "DOD-1", "MS-1", "DOC-1"][i],
    ...(kind === "Milestone" ? { due: d(10) } : {}),
    kind: kind as Project["artifacts"][number]["kind"],
    title: [
      "Passwordless sign-in",
      "Use device-bound tokens",
      "Expired link",
      "Mobile release",
      "Private beta",
      "API conventions",
    ][i],
    body: [
      "Send a login link\nReject expired links",
      "Avoid persistent passwords. Alternative: one-time code.",
      "Open a link after expiry. Expect a new link prompt.",
      "Peer review and accessibility checks complete",
      "Target " + d(10),
      "Use stable request IDs.",
    ][i],
    source: "Kickoff notes · §" + (i + 1),
    links: i && i !== 3 ? ["REQ-1@1"] : [],
    at: now(),
    author: p.me,
    approved: true,
    revision: 1,
  }));
  const titles = [
    "Build onboarding flow",
    "Implement auth API",
    "Validate deep links",
    "Review checkout copy",
    "Sync offline changes",
    "Refresh app icons",
    "Test push notifications",
    "Configure analytics",
    "Fix session timeout",
    "Polish loading states",
    "Document endpoints",
    "Prepare beta build",
  ];
  p.tasks = titles.map((title, i) => ({
    ...blank(p),
    id: "PB-" + (101 + i),
    title,
    criteria: "Verify " + title.toLowerCase() + " on iOS and Android",
    status: (
      [
        "In progress",
        "Blocked",
        "Backlog",
        "In review",
        "In progress",
        "Backlog",
        "In progress",
        "Done",
        "Blocked",
        "Done",
        "In review",
        "Draft",
      ] as const
    )[i],
    start: d(i - 4),
    date: d(i === 3 ? 0 : i + 1),
    hours: i === 11 ? null : 4 + (i % 3),
    skills: ["Design", "API", "QA"][i % 3],
    owner: i === 2 || i === 11 ? "" : p.members[1 + (i % 3)].id,
    revision: 1,
    requirement: "REQ-1",
    deps: i === 2 ? ["PB-102"] : i === 11 ? ["PB-103", "PB-105"] : [],
    labels: "Mobile",
  }));
  p.sources = [
    {
      id: "SU-01",
      text: "09:30 Ananya: PB-101 needs two extra days for the accessibility pass.\n09:32 Priya: I can take PB-103.\n09:34 Rohan: PB-105 is ready for review.",
      revision: 1,
      at: now(),
      author: p.me,
      date: today,
      consent: true,
    },
  ];
  const q = (i: number, patch: Partial<Task>, title: string, n: number) =>
    proposal(
      p.tasks[i],
      patch,
      "Daily standup · " + p.tasks[i].id,
      title,
      "SU-01@1",
      p.sources[0].text.split("\n")[n],
    );
  p.proposals = [
    q(0, { date: d(3) }, "Extend onboarding deadline", 0),
    {
      ...q(
        2,
        { owner: p.members[3].id },
        "Assign deep link testing to Priya",
        1,
      ),
      profile: 1,
    },
    q(4, { status: "In review" }, "Move offline sync to review", 2),
  ];
  p.agenda = [
    { time: "09:30", title: "Daily standup", detail: "Engineering team" },
    { time: "11:00", title: "Design review", detail: "Onboarding flow" },
    { time: "14:30", title: "Sprint planning", detail: "Atlas Mobile" },
    { time: "16:00", title: "QA handoff", detail: "Private beta" },
  ];
  p.audit = [{ at: now(), actor: "Demo", action: "Loaded synthetic project" }];
  return p;
}
