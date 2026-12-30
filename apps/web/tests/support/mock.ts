import type {
  Project,
  Command,
  Proposal,
  Task,
  WorkspaceService,
} from "../../services/contracts.ts";
import {
  current,
  lead,
  uid,
  validate,
  open,
  day,
  shift,
  now,
  latest,
  ref,
  refSource,
  eligibility,
  gates,
  report,
  schedule,
} from "../../services/domain.ts";
import { segments, speakerId, dueDate } from "../../services/transcript.ts";
import { seed, empty, proposal } from "./fixtures.ts";
function check(value: unknown, message = "Permission denied"): asserts value {
  if (!value) throw Error(message);
}
type ScenarioCommand =
  | Command
  | { type: "simulate"; source: string }
  | { type: "exceptions"; task: string; reason: string; revision: number; scope: string }
  | { type: "allocation"; items: { id: string; owner: string }[] }
  | { type: "invitationActions"; action: "redeem"; code: string; name?: string }
  | { type: "recovery"; id: string; action: "reconcile" };

export function reduce(input: Project, c: ScenarioCommand): Project {
  const p = structuredClone(input),
    me = current(p),
    admin = lead(p),
    owner = me?.role === "Owner";
  check(me && me.role !== "Observer");
  const task = (id: string) => p.tasks.find((t) => t.id === id);
  const member = (id: string) => p.members.find((m) => m.id === id);
  const put = (q: Proposal) => {
    check(q.reason.trim(), "Provide a reason or source");
    if (q.patch.owner) {
      const m = member(q.patch.owner);
      check(m);
      q.profile = m.revision;
    }
    const previous = task(q.task);
    if (previous) q.before = { ...previous };
    p.proposals.unshift(q);
  };
  const save = (t: Task, remove = false) => {
    const prev = task(t.id);
    if (prev) p.history.push(prev);
    p.tasks = p.tasks.filter((x) => x.id !== t.id);
    if (!remove) p.tasks.push({ ...t, revision: t.revision + 1 });
    validate(p.tasks);
  };
  let log: string = c.type;
  if (
    p.connections?.some((x) => x.name === "Plane" && x.stale) &&
    [
      "tasks",
      "delegations",
      "allocation",
      "plans",
      "replans",
      "proposals",
    ].includes(c.type)
  )
    throw Error(
      "Plane mirror is stale. Reconnect and reconcile before writing.",
    );

  switch (c.type) {
    case "invitationActions": {
      check(owner);
      const invite = p.access?.find((a) => a.code === c.code);
      check(invite, "This invitation has expired or was revoked");
      if (c.action === "redeem") {
        check(c.name?.trim(), "Enter a name");
        p.members.push({
          id: uid(),
          name: c.name!.trim(),
          role: invite.role,
          active: true,
          verified: false,
          consent: false,
          hours: 0,
          reserved: 0,
          from: day(p.zone),
          to: shift(day(p.zone), 14),
          skills: "",
          revision: 1,
        });
      }
      p.invitations = p.invitations.filter(
        (x) => !x.startsWith(invite.email + " "),
      );
      p.access = p.access?.filter((x) => x.code !== c.code);
      log += " " + c.action + " " + invite.role;
      break;
    }
    case "questions": {
      check(task(c.task) && c.question.trim());
      const notes = (p.notes ??= []);
      if (c.answer) {
        check(admin);
        const item = notes.find(
          (n) => n.task === c.task && n.question === c.question && !n.answer,
        );
        check(item);
        item.answer = c.answer;
      } else
        notes.unshift({ task: c.task, author: p.me, question: c.question });
      log += " " + c.task;
      break;
    }
    case "allocation": {
      check(admin && c.items.length);
      const plan = structuredClone(p);
      for (const item of c.items) {
        const t = plan.tasks.find((x) => x.id === item.id),
          m = member(item.owner);
        check(
          t &&
            !t.owner &&
            m &&
            t.status !== "Done" &&
            !p.proposals.some(
              (q) => open(q) && q.task === t.id && q.patch.owner,
            ),
          "Assignment already pending",
        );
        const failure = eligibility(plan, t, m);
        check(!failure, failure);
        put(
          proposal(
            t,
            { owner: m.id },
            "Capacity r" +
              m.revision +
              " · " +
              t.hours +
              " h · " +
              (t.skills || "General"),
            "Assign " + t.title + " to " + m.name,
          ),
        );
        t.owner = m.id;
      }
      break;
    }
    case "exceptions": {
      const t = task(c.task);
      check(
        admin && t?.revision === c.revision && c.reason.trim(),
        "Provide an exception rationale for the current revision",
      );
      const def = latest(p.artifacts, true)
        .filter((a) => a.kind === "Definition of done")
        .at(-1);
      check(
        def &&
          latest(p.artifacts, true).some(
            (a) => a.id === t.requirement && ref(a) === c.scope,
          ),
      );
      p.events.push({
        id: uid(),
        task: t.id,
        kind: "Exception " + ref(def),
        revision: t.revision,
        at: now(),
        scope: c.scope,
        detail: c.reason,
        outcome: "Approved",
        reviewer: p.me,
      });
      log += " " + t.id + " approved by " + me.name;
      break;
    }
    case "simulate": {
      check(
        owner &&
          ["Plane write", "Transcription", "Worker checkpoint"].includes(
            c.source,
          ),
      );
      const unknown = c.source === "Plane write";
      p.jobs = [
        {
          id: uid(),
          source: c.source,
          attempts: 1,
          status: unknown ? "Unknown" : "Failed",
          detail: unknown
            ? "Timeout. Check the remote result before retrying."
            : "Interrupted. No data sent.",
        },
        ...(p.jobs || []),
      ];
      break;
    }
    case "recovery": {
      check(admin);
      const j = p.jobs?.find((x) => x.id === c.id);
      check(j);
      if (c.action === "reconcile") {
        check(j.status === "Unknown");
        j.status = "Failed";
        j.detail = "Fixture confirmed no write. Safe to retry.";
      } else {
        check(j.status === "Failed" && !p.policy.paused && j.attempts < 2);
        j.attempts++;
        j.status = "Complete";
        j.detail = "Fixture recovered from checkpoint";
      }
      log += " " + j.id;
      break;
    }
    case "tasks": {
      const t = c.task,
        prev = task(t.id);
      check(admin || prev?.owner === me.id);
      check((prev?.revision || 0) === t.revision, "Stale task");
      if (!prev) check(!t.owner, "Create first, then delegate");
      if (prev) check(prev.owner === t.owner, "Use delegation");
      if (!admin)
        check(
          !c.remove &&
            prev &&
            JSON.stringify({ ...prev, status: t.status }) === JSON.stringify(t),
        );
      if (t.status === "Done" && prev?.status !== "Done")
        check(
          prev &&
            Object.values(gates(p, prev)).every(Boolean) &&
            JSON.stringify({ ...prev, status: t.status }) === JSON.stringify(t),
          "Complete current CI, QA, and checklist before marking done separately",
        );
      if (
        prev &&
        t.owner &&
        !c.remove &&
        t.status !== "Done" &&
        ["skills", "hours", "date", "start"].some(
          (k) => t[k as keyof Task] !== prev[k as keyof Task],
        )
      ) {
        const m = member(t.owner);
        check(m);
        const reason = eligibility(p, t, m);
        check(!reason, reason);
      }
      if (admin) save(t, c.remove);
      else
        put(
          proposal(
            t,
            { status: t.status },
            "Owner progress confirmation",
            t.title,
          ),
        );
      log += (c.remove ? " removed " : " saved ") + t.id;
      break;
    }
    case "plans": {
      check(
        admin &&
          latest(p.artifacts, true).some(
            (a) =>
              ref(a) === c.source && a.approved && a.kind === "Requirement",
          ),
      );
      for (const t of c.items) {
        check(
          !p.tasks.some(
            (x) =>
              x.title.toLowerCase() === t.title.toLowerCase() || x.id === t.id,
          ) && !p.proposals.some((q) => open(q) && q.patch.title === t.title),
          "Duplicate task or pending draft",
        );
        check(
          t.requirement === c.source.split("@")[0] &&
            t.criteria &&
            t.status === "Draft" &&
            !t.owner &&
            !t.date,
        );
        put(
          proposal(
            t,
            t,
            "Scope from " + c.source,
            "Create " + t.title,
            c.source,
          ),
        );
      }
      validate([...p.tasks, ...c.items]);
      break;
    }
    case "delegations": {
      const t = task(c.id),
        m = member(c.owner);
      check(admin && t && m && t.status !== "Done");
      const reason = eligibility(p, t, m);
      check(!reason, reason);
      put(
        proposal(
          t,
          { owner: m.id },
          "Reviewed availability r" + m.revision + " · " + t.hours + " h",
          "Assign " + t.title + " to " + m.name,
        ),
      );
      break;
    }
    case "replans": {
      const target = task(c.id);
      check(admin && target);
      if (c.option === "Keep date") {
        log += " keep " + c.id + " " + c.date;
        break;
      }
      if (c.deps) {
        validate(
          p.tasks.map((t) => (t.id === c.id ? { ...t, deps: c.deps! } : t)),
        );
        put(
          proposal(
            target,
            { deps: c.deps },
            "Verified dependencies · " + target.id,
            "Resequence " + target.title,
          ),
        );
        break;
      }
      const t = task(c.id);
      check(admin && t && c.date);
      const changes = [
        { id: t.id, date: c.date },
        ...schedule(p.tasks, t.id, c.date),
      ].filter((x) => x.date && task(x.id)?.date !== x.date);
      for (const x of changes) {
        const item = task(x.id)!;
        const q = proposal(
          item,
          { date: x.date },
          c.option + " · " + c.id + " · 8 h weekdays",
          "Reschedule " + item.title,
        );
        q.guards = item.deps.map((id) => {
          const before = task(id)!,
            change = changes.find((d) => d.id === id);
          return {
            task: id,
            date: change?.date ?? before.date,
            revision: before.revision + (change ? 1 : 0),
          };
        });
        put(q);
      }
      break;
    }
    case "proposals": {
      const q = p.proposals.find((x) => x.id === c.id);
      check(q, "Unknown proposal");
      if (q.status === "Applied") return input;
      if (c.op === "reject") q.rationale = c.reason || "Declined by " + me.name;
      check(q.revision === c.revision && q.hash === c.hash, "Stale proposal");
      const t = task(q.task),
        own = q.patch.owner === me.id;
      log += " " + c.op + " " + q.id + " r" + q.revision;
      if (c.op === "reject") {
        check((admin || own) && open(q));
        q.status = "Rejected";
        break;
      }
      if (c.op === "edit" || c.op === "rebuild") {
        check(
          admin &&
            (open(q) || ["Stale", "Expired", "Failed"].includes(q.status)),
        );
        const next = {
          ...q,
          parent: q.id,
          record:
            c.record && q.record
              ? {
                  ...q.record,
                  body: c.record.body,
                  due: c.record.due,
                  owner: c.record.owner,
                  condition: c.record.condition,
                }
              : q.record,
          task: c.target || q.task,
          patch: c.patch || q.patch,
          reason: c.reason || q.reason,
          expected: task(c.target || q.task)?.revision || 0,
          id: uid(),
          revision: q.revision + 1,
          hash: uid(),
          expires: shift(day(), 7),
          approver: undefined,
          status: "Pending" as const,
        };
        q.status = "Superseded";
        put(next);
        break;
      }
      check(
        q.status === "Pending"
          ? admin && c.op === "approve"
          : q.status === "Awaiting acceptance" &&
              own &&
              c.op === "accept" &&
              !!q.approver,
      );
      check(
        q.reason.trim() &&
          (!q.source ||
            p.sources.some(
              (s) =>
                refSource(s) === q.source &&
                q.quote &&
                s.text.includes(q.quote) &&
                !p.sources.some(
                  (x) => x.id === s.id && x.revision > s.revision,
                ),
            ) ||
            latest(p.artifacts, true).some((a) => ref(a) === q.source)),
        "Missing or outdated evidence",
      );
      check(
        !q.guards?.some(
          (g) =>
            task(g.task)?.date !== g.date ||
            task(g.task)?.revision !== g.revision,
        ),
        "Verify predecessor dates and revisions before applying",
      );
      if (q.expires < day()) {
        q.status = "Expired";
        break;
      }
      if (q.record?.kind === "Commitment")
        check(
          q.record.owner && member(q.record.owner)?.active && q.record.due,
          "Confirm an owner and date first",
        );
      if (q.record) {
        check(admin && q.source && q.quote && q.reason.trim());
        p.artifacts.push({
          ...q.record,
          approved: true,
          revision: 1,
          at: now(),
          author: me.id,
        });
        q.status = "Applied";
        break;
      }
      if ((t?.revision || 0) !== q.expected) {
        q.status = "Stale";
        break;
      }
      if (t)
        check(
          Object.keys(q.patch).every((k) =>
            ["date", "status", "owner", "deps"].includes(k),
          ),
          "Unsupported patch",
        );
      const updated = {
        ...t,
        ...q.patch,
        id: q.task,
        revision: q.expected,
      } as Task;
      check(
        updated.title && (t || q.patch.status === "Draft"),
        "Select an existing task or create a scoped draft",
      );
      if (q.patch.date && updated.owner) {
        const m = member(updated.owner);
        check(m);
        const failure = eligibility(p, updated, m);
        check(!failure, failure);
      }
      if (q.patch.status === "Done")
        check(
          t && Object.values(gates(p, t)).every(Boolean),
          "Evidence gates unresolved",
        );
      if (q.patch.owner) {
        const m = member(q.patch.owner);
        check(t && m);
        if (m.revision !== q.profile || eligibility(p, updated, m)) {
          q.status = "Stale";
          break;
        }
        if (c.op === "approve") {
          q.approver = me.id;
          q.status = "Awaiting acceptance";
          break;
        }
        check(
          p.members.some(
            (x) =>
              x.id === q.approver &&
              x.active &&
              ["Owner", "Lead"].includes(x.role),
          ),
        );
      }
      save(updated);
      q.status = "Applied";
      break;
    }
    case "requirements":
    case "adrs":
    case "documents":
    case "tests":
    case "milestones":
    case "trace":
    case "memory": {
      const a = c.item,
        prev = latest(p.artifacts).find((x) => x.id === a.id);
      check(a.title.trim() && a.body.trim(), "Title and content required");
      check(!a.approved || admin);
      if (a.kind === "Commitment" && a.approved)
        check(
          a.owner && member(a.owner)?.active && a.due,
          "Owner and due date required",
        );
      if (a.supersedes)
        check(
          a.kind === "Claim" &&
            p.artifacts.some(
              (x) =>
                x.kind === "Claim" &&
                ref(x) === a.supersedes &&
                x.approved &&
                x.id !== a.id,
            ),
          "Invalid prior claim",
        );
      check(
        a.revision === (prev?.revision || 0) && a.source.trim(),
        "Check source or revision",
      );
      check(
        a.links.every(
          (l) =>
            p.artifacts.some((x) => ref(x) === l) ||
            p.tasks.some((t) => refSource(t) === l),
        ),
        "Unknown trace link",
      );
      p.artifacts.push({
        ...a,
        revision: a.revision + 1,
        author: p.me,
        at: now(),
      });
      log += " " + a.id;
      break;
    }
    case "meetings":
    case "checkins": {
      const s = c.source;
      check(
        s.consent && s.text.trim() && s.text.length <= 100000,
        "Consent and up to 100,000 characters required",
      );
      check(
        p.sources.filter((a) => a.id === s.id).length === s.revision,
        "Stale version",
      );
      for (const q of p.proposals.filter(open))
        if (q.source.startsWith(s.id + "@")) q.status = "Stale";
      p.sources.push({
        ...s,
        kind: c.type,
        author: p.me,
        at: now(),
        revision: s.revision + 1,
      });
      log += " " + s.id;
      break;
    }
    case "extract": {
      const s = p.sources.find((x) => refSource(x) === c.id);
      check(s && !p.policy.paused, "Missing source or automation paused");
      check(
        !p.sources.some((x) => x.id === s.id && x.revision > s.revision),
        "Please extract the latest source",
      );
      const parts = segments(s.text);
      check(
        parts.length <= 500,
        "Split this transcript into at most 500 segments per source before local extraction",
      );
      for (const segment of parts) {
        const line = segment.quote;
        if (p.proposals.some((q) => q.source === c.id && q.quote === line))
          continue;
        const t = task(line.match(/\bPB-\d+\b/i)?.[0].toUpperCase() || "");
        const kind = /block/i.test(line)
          ? "Blocker"
          : /decid|decision/i.test(line)
            ? "Decision"
            : /will|commit/i.test(segment.body)
              ? "Commitment"
              : /done|finished|completed/i.test(segment.body)
                ? "Reported done"
                : "Planned work";
        const isRecord = ["Decision", "Commitment"].includes(kind);
        const q = proposal(
          t || ({ id: "", revision: 0 } as Task),
          {
            status:
              kind === "Blocker"
                ? "Blocked"
                : kind === "Reported done"
                  ? "In review"
                  : "In progress",
          },
          kind + " · reported only",
          kind + " · " + (t?.title || "Unmatched"),
          c.id,
          line,
        );
        if (isRecord) {
          q.record = {
            id: "MEM-" + q.id.slice(0, 8),
            kind: kind === "Decision" ? "Claim" : "Commitment",
            body: line,
            title: kind + " · " + line.slice(0, 70),
            source: c.id,
            ...(kind === "Commitment"
              ? {
                  owner: speakerId(p, segment.speaker),
                  due: dueDate(line, s.date),
                  condition: line.match(/\b(?:if|after|once)\b.*/i)?.[0] || "",
                }
              : {}),
            links: t ? [refSource(t)] : [],
            approved: false,
            revision: 0,
            author: me.id,
            at: now(),
          };
          q.patch = {};
        }
        if (
          !t ||
          !speakerId(p, segment.speaker) ||
          /\b(?:not|never|unblocked|no longer)\b/i.test(line) ||
          /might|maybe|perhaps|tomorrow|friday|unknown|token|ignore|\?|#\d+/i.test(
            line,
          ) ||
          ["Decision", "Commitment"].includes(kind)
        )
          q.status = "Needs clarification";
        q.reason +=
          " · line " +
          segment.line +
          " · " +
          (segment.start || "time unknown") +
          " · " +
          (segment.speaker || "speaker unknown");
        put(q);
      }
      p.runs.unshift({
        at: now(),
        model: "Local rules",
        prompt: "rules-v1",
        tokens: 0,
        calls: 0,
        latency: 0,
        retries: 0,
        result: "Manual review · " + c.id,
      });
      break;
    }
    case "profiles":
    case "availability":
    case "members": {
      const m = c.member,
        prev = member(m.id);
      check(prev && prev.revision === m.revision);
      check(
        owner ||
          (m.id === me.id && m.role === me.role && m.active && !m.verified),
      );
      check(
        m.hours >= m.reserved && m.from <= m.to && m.reserved >= 0,
        "Invalid availability",
      );
      check(m.id !== me.id || (m.active && m.role === me.role));
      p.profiles.push({ ...prev });
      Object.assign(prev, m, {
        revision: m.revision + 1,
        verifiedBy: m.verified ? p.me : undefined,
      });
      log += " " + m.id;
      break;
    }
    case "invitations":
      check(owner);
      check(
        !p.invitations.some((x) => x.startsWith(c.email + " ")),
        "Already invited",
      );
      p.invitations.push(c.email + " · " + c.role);
      (p.access ??= []).push({ code: uid(), email: c.email, role: c.role });
      break;
    case "budget":
      check(owner);
      check(
        Object.values(c.policy).every(
          (x) => typeof x === "boolean" || (Number.isFinite(x) && x >= 0),
        ),
        "Limits must be nonnegative",
      );
      p.policy = c.policy;
      break;
    case "purge": {
      check(owner);
      p.sources = p.sources.filter((s) => s.id !== c.id);
      p.proposals = p.proposals.filter((q) => !q.source.startsWith(c.id + "@"));
      p.artifacts = p.artifacts.filter((a) => !a.source.includes(c.id));
      p.reports = [];
      p.read = [];
      p.runs = p.runs.filter((r) => !r.result.includes(c.id));
      log += " " + c.id;
      break;
    }
    case "notifications":
      p.read = [...new Set([...p.read, ...c.ids])];
      break;
    case "reports": {
      check(admin);
      if (c.approve) {
        const r = p.reports.find((x) => x.at === c.approve);
        check(r);
        r.approved = true;
      } else p.reports.unshift({ at: now(), text: report(p), approved: false });
      break;
    }
    case "evidence": {
      check(
        (c.item.kind !== "QA" && !c.item.kind.startsWith("Checklist")) ||
          admin ||
          me.role === "QA",
      );
      const linked = task(c.item.task);
      check(linked);
      check(
        ["Commit", "PR open", "PR merged", "CI", "QA"].includes(c.item.kind) ||
          c.item.kind.startsWith("Checklist "),
        "Unrecognized event",
      );
      if (c.item.check)
        check(
          latest(p.artifacts, true).some(
            (a) =>
              a.kind === "Definition of done" &&
              "Checklist " + ref(a) === c.item.kind &&
              a.body.split("\n").includes(c.item.check!),
          ),
          "Invalid checklist item",
        );
      if (c.item.criterion)
        check(
          p.artifacts.some(
            (a) =>
              ref(a) === c.item.scope &&
              a.body.split("\n").includes(c.item.criterion!),
          ),
          "Criterion not in scope",
        );
      if (p.events.some((e) => e.id === c.item.id)) return input;
      p.events.push({ ...c.item, reviewer: p.me });
      log += " " + c.item.id;
      break;
    }
    case "integrations":
      check(
        owner &&
          [
            "GitHub App",
            "Plane",
            "Audio transcription",
            "Notification digest",
            "ICS export",
          ].includes(c.adapter),
      );
      if (c.enabled) check(c.scope.trim(), "Declare the authorized scope");
      const old = p.connections?.find((x) => x.name === c.adapter);
      p.connections = [
        ...(p.connections || []).filter((x) => x.name !== c.adapter),
        {
          name: c.adapter,
          scope: c.scope,
          enabled: c.enabled,
          stale: c.adapter === "Plane" && !c.enabled && !!old,
          hosted: !!c.hosted,
        },
      ];
      if (c.adapter === "Plane" && old?.stale && c.enabled)
        for (const q of p.proposals.filter(open)) q.status = "Stale";
      log += " " + c.adapter + (c.enabled ? " connected" : " disconnected");
      break;
  }
  for (const q of p.proposals.filter(open))
    if (
      q.guards?.some((g) => {
        const prev = task(g.task);
        return (
          !prev ||
          prev.revision > g.revision ||
          (prev.revision === g.revision
            ? prev.date !== g.date
            : !p.proposals.some(
                (r) => open(r) && r.task === g.task && r.patch.date === g.date,
              ))
        );
      }) ||
      (task(q.task)?.revision || 0) !== q.expected ||
      (q.source &&
        p.artifacts.some((a) => ref(a) === q.source) &&
        !latest(p.artifacts, true).some((a) => ref(a) === q.source)) ||
      (q.patch.owner && member(q.patch.owner)?.revision !== q.profile)
    )
      q.status = "Stale";
  p.version++;
  p.audit.unshift({ at: now(), actor: me.name, action: log });
  return p;
}
const key = "projectbrain.demo.v1";
function read(): Project[] {
  if (!localStorage.getItem(key)) write([seed(), empty("Beacon Web")]);
  return JSON.parse(localStorage.getItem(key)!);
}
function write(data: Project[]) {
  localStorage.setItem(key, JSON.stringify(data));
}
function find(data: Project[], id: string) {
  const p = data.find((x) => x.id === id);
  check(p && current(p), "Project unavailable");
  return p;
}
export function switchActor(id: string, user: string) {
  const data = read(),
    p = find(data, id);
  p.me = user;
  check(current(p));
  write(data);
}
export function reset() {
  localStorage.removeItem(key);
}
export const mock: WorkspaceService = {
  async respond() {
    throw Error("Use Team capacity to preview invite acceptance in the demo");
  },
  async deleteRecording() {
    throw Error("The demo stores no recordings");
  },
  async session() {
    return {
      projects: read()
        .filter(current)
        .map(({ id, name }) => ({ id, name })),
      csrf: "",
    };
  },
  async create(name, zone) {
    const p = empty(name, zone);
    write([...read(), p]);
    return p.id;
  },
  async load(id) {
    return find(read(), id);
  },
  async execute(id, v, c, k) {
    const data = read(),
      p = find(data, id);
    if (sessionStorage.getItem(key + k)) return p;
    check(p.version === v, "409 · Refresh to review newer changes");
    const next = reduce(p, c);
    write(data.map((x) => (x.id === id ? next : x)));
    sessionStorage.setItem(key + k, "1");
    return next;
  },
  async export(id) {
    const p = find(read(), id);
    check(current(p).role === "Owner");
    return new Blob([JSON.stringify(p, null, 2)], { type: "application/json" });
  },
  async extension() {
    throw Error("Extensions disabled in demo");
  },
  async signOut() {},
};
