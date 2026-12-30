"use client";
import { useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  AudioLines,
  BrainCircuit,
  Check,
  ChevronDown,
  Files,
  FlaskConical,
  GanttChartSquare,
  GitBranch,
  History,
  Plus,
  RotateCcw,
  Settings,
  TriangleAlert,
  Users,
} from "../components/icons";
import { FeatureArt } from "../components/feature-art";
import { Appearance } from "../components/appearance";
import { Logo } from "../components/logo";

const details = [
  [
    "memory",
    "Project memory",
    "Find the standup quote, requirement version or test result behind a decision.",
  ],
  [
    "capacity",
    "Team capacity",
    "Check declared skills and available hours. A lead approves the assignment and the teammate accepts it.",
  ],
  [
    "release",
    "Release checks",
    "See missing QA results and failed checks before closing a task. Your team decides when to release.",
  ],
] as const;

const loopStages = [
  {
    step: "01",
    title: "Capture with consent",
    body: "Paste standup notes, upload VTT/SRT captions, or log a 4-field check-in. Uncertain speakers and missing times stay explicitly marked.",
    Icon: AudioLines,
    tone: "c0",
  },
  {
    step: "02",
    title: "Extract & cite spans",
    body: "Local rules or approved models surface blockers, commitments, and scope items—each anchored to an immutable source revision and quote.",
    Icon: BrainCircuit,
    tone: "c1",
  },
  {
    step: "03",
    title: "Review & delegate",
    body: "Leads inspect before/after diffs before tasks or dates shift. Assignments verify reviewed skills and capacity, then await assignee acceptance.",
    Icon: Users,
    tone: "c3",
  },
  {
    step: "04",
    title: "Verify before Done",
    body: "Merged PRs provide delivery context, never automatic completion. Tasks close only after CI, QA criteria, and checklist gates pass on one revision.",
    Icon: FlaskConical,
    tone: "c2",
  },
] as const;

const roleMatrix = {
  Owner: {
    summary:
      "Full workspace governance, member invitations, model budgets, integrations, and emergency kill switch.",
    can: [
      "Invite or revoke members and review declared capacity",
      "Configure monthly AI budget limits and pause automation",
      "Approve scope, assignments, dates, and source purges",
    ],
    guard:
      "Even Owners cannot bypass evidence gates on Done or let agents self-approve.",
  },
  Lead: {
    summary:
      "Coordinates delivery across requirements, task planning, replanning, and approval reviews.",
    can: [
      "Approve requirements, ADRs, milestones, and task drafts",
      "Review standup extractions and propose date or assignment changes",
      "Publish approved project status reports",
    ],
    guard:
      "Cannot edit member roles, policy budgets, or purge historical sources.",
  },
  Developer: {
    summary:
      "Owns day-to-day execution, capacity declarations, and draft proposals without silent schedule changes.",
    can: [
      "Accept or decline proposed task assignments",
      "Update status on assigned tasks and draft requirements or ADRs",
      "Declare own skills, working hours, and availability windows",
    ],
    guard:
      "Cannot approve own scope, reassign teammates, or mark tasks Done without passing checks.",
  },
  QA: {
    summary:
      "Maintains release verification, test cases, and per-criterion pass/fail evidence on exact revisions.",
    can: [
      "Record QA results tied to acceptance criteria and commit refs",
      "Verify definition-of-done checklist items against current revisions",
      "Accept assigned verification tasks and update own availability",
    ],
    guard:
      "Cannot alter approved scope dates or release software autonomously.",
  },
  Observer: {
    summary:
      "Read-only stakeholder access restricted strictly to approved reports and high-level audit summaries.",
    can: [
      "Read lead-approved snapshot reports",
      "Inspect redacted high-level audit summaries",
    ],
    guard:
      "Drafts, unapproved notes, raw transcripts, and private run telemetry remain hidden.",
  },
} as const;

type RoleKey = keyof typeof roleMatrix;

const guardrails = [
  {
    title: "No hidden recording or scoring",
    body: "Never ranks contributors, infers private availability, or joins meetings silently without explicit consent.",
    Icon: TriangleAlert,
    tone: "c2",
  },
  {
    title: "Strict project isolation",
    body: "Every task, requirement, source revision, and retrieval query is scoped strictly to its own project boundary.",
    Icon: GitBranch,
    tone: "c0",
  },
  {
    title: "Budget caps & instant kill switch",
    body: "Monthly call and cost limits fail closed to deterministic local rules and manual entry whenever paused.",
    Icon: Settings,
    tone: "c1",
  },
  {
    title: "Durable checkpoints & audit trail",
    body: "Ambiguous external writes require reconciliation before retry, and stale proposals invalidate automatically.",
    Icon: History,
    tone: "c3",
  },
] as const;

export function Landing({ href = "/workspace" }: { href?: string }) {
  const [role, setRole] = useState<RoleKey>("Lead");
  const currentRole = roleMatrix[role];
  const signInHref = "/signin";
  return (
    <div id="top" className="landing">
      <div className="landing-nav">
        <a className="brand" href="#top">
          <Logo />
          ProjectBrain
        </a>
        <div className="jump">
          <a href="#workflow">How it works</a>
          <a href="#features">Features</a>
          <a href="#governance">Governance</a>
          <a href="#faq">FAQ</a>
          <a href={signInHref}>Sign in</a>
        </div>
        <div className="row">
          <Appearance />
          <a className="pill glass" href={href}>
            Open workspace <ArrowUpRight size={16} />
          </a>
        </div>
      </div>
      <div className="intro">
        <div className="ornament" aria-hidden>
          <Logo />
        </div>
        <div className="intro-kicker">
          Project coordination for software teams
        </div>
        <h1>
          From standup to <em>next steps.</em>
        </h1>
        <p>
          Turn team updates into proposed tasks and timeline changes. Review the
          evidence before anything moves.
        </p>
        <div className="row">
          <a className="pill primary" href={href}>
            {"Open workspace"} <ArrowRight size={17} />
          </a>
          <a className="pill glass" href="#workflow">
            See how it works <ChevronDown size={16} />
          </a>
        </div>
      </div>
      <section className="landing-section" id="workflow">
        <div className="mini-label">Coordination loop</div>
        <h2>One calm loop from update to verified delivery.</h2>
        <div className="loop-grid">
          {loopStages.map(({ step, title, body, Icon, tone }) => (
            <article className="loop-card" key={step}>
              <div className="between">
                <span className={"tile " + tone}>
                  <Icon size={20} />
                </span>
                <span className="mini-label">Step {step}</span>
              </div>
              <h3>{title}</h3>
              <p>{body}</p>
            </article>
          ))}
        </div>
      </section>
      <section className="landing-section" id="features">
        <div className="mini-label">Inside the workspace</div>
        <h2>What changed, and why?</h2>
        <div className="feature-grid">
          {details.map(([kind, title, body]) => (
            <article key={title}>
              <FeatureArt kind={kind} />
              <h3>{title}</h3>
              <p>{body}</p>
            </article>
          ))}
        </div>
        <div className="detail-split">
          <article className="spotlight-card">
            <div className="between">
              <span className="mini-label">Dependency propagation</span>
              <span className="badge c0">
                <GanttChartSquare size={14} /> Explicit graph
              </span>
            </div>
            <h3>Inspect downstream impact before shifting a date.</h3>
            <p>
              Predecessor approvals guard every linked task. Unestimated items
              stay explicitly <strong>Unknown</strong> instead of inventing
              schedules.
            </p>
          </article>
          <article className="spotlight-card">
            <div className="between">
              <span className="mini-label">Versioned traceability</span>
              <span className="badge c1">
                <Files size={14} /> As-of search
              </span>
            </div>
            <h3>Compare revisions, claims, and exact citations.</h3>
            <p>
              Requirements, ADRs, commitments, and test results preserve
              immutable versions. Conflicting claims surface side-by-side rather
              than overwriting history.
            </p>
          </article>
        </div>
      </section>
      <section className="landing-section" id="governance">
        <div className="mini-label">Authority & guardrails</div>
        <h2>Humans stay accountable at every gate.</h2>
        <div className="governance-grid">
          <div className="spotlight-card role-panel">
            <div className="between">
              <h3>Role permissions</h3>
              <span className="badge c0">5 roles</span>
            </div>
            <div
              className="role-tabs"
              role="tablist"
              aria-label="Project roles"
            >
              {(Object.keys(roleMatrix) as RoleKey[]).map((key) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={role === key}
                  className={role === key ? "selected" : ""}
                  onClick={() => setRole(key)}
                >
                  {key}
                </button>
              ))}
            </div>
            <div className="role-detail" aria-live="polite">
              <p>{currentRole.summary}</p>
              <ul className="role-list">
                {currentRole.can.map((item) => (
                  <li key={item}>
                    <Check size={15} />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
              <div className="role-guard">
                <TriangleAlert size={15} />
                <span>{currentRole.guard}</span>
              </div>
            </div>
          </div>
          <div className="spotlight-card guardrail-panel">
            <div className="between">
              <h3>Built-in safeguards</h3>
              <span className="badge c3">Fail-closed</span>
            </div>
            <div className="guardrail-list">
              {guardrails.map(({ title, body, Icon, tone }) => (
                <div className="guardrail-item" key={title}>
                  <span className={"tile " + tone}>
                    <Icon size={18} />
                  </span>
                  <div>
                    <strong>{title}</strong>
                    <small>{body}</small>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>
      <section className="landing-section faqs" id="faq">
        <h2>Common questions</h2>
        {[
          [
            "What can I try here?",
            "Open your workspace to review tasks, capture approved standups and check evidence. Access depends on your project role.",
          ],
          [
            "Does ProjectBrain record meetings?",
            "The core workspace accepts a transcript or a written check-in with consent. It does not silently join or record meetings.",
          ],
          [
            "Who approves changes?",
            "Owners and leads approve proposed work. New assignments also require the assignee’s acceptance.",
          ],
          [
            "How does AI model usage and cost control work?",
            "Deterministic local rules handle extraction out of the box with zero external calls. Hosted checks require explicit Owner approval, respect monthly budget caps, and fall back to manual mode whenever paused.",
          ],
          [
            "Can a merged PR mark a task Done automatically?",
            "No. Merged PRs and verified CI results record delivery activity, while closing a task as Done requires passing CI, verified acceptance criteria, and checklist confirmations on the same revision.",
          ],
          [
            "What happens when someone’s availability changes?",
            "Updated capacity declarations require fresh owner review, and pending assignment proposals tied to the old profile revision automatically turn stale until re-verified.",
          ],
        ].map(([q, a]) => (
          <details key={q}>
            <summary>
              {q}
              <Plus size={18} />
            </summary>
            <p>{a}</p>
          </details>
        ))}
      </section>
      <section className="cta-band" aria-label="Workspace access">
        <div className="mini-label">Ready when your team is</div>
        <h2>Keep every decision traceable.</h2>
        <p>
          Sign in to coordinate tasks, standups, and release checks with full
          human oversight.
        </p>
        <div className="row">
          <a className="pill primary" href={signInHref}>
            Sign in to workspace <ArrowRight size={16} />
          </a>
          <a className="pill glass" href="#workflow">
            Review the workflow <RotateCcw size={15} />
          </a>
        </div>
      </section>
      <footer>
        <a href={signInHref}>Sign in</a>
        <a className="brand" href="#top">
          <Logo />
          ProjectBrain
        </a>
        <a href={href}>
          Open workspace <ArrowUpRight size={16} />
        </a>
      </footer>
    </div>
  );
}
