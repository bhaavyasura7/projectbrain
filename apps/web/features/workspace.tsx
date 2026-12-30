"use client";
import { localProjects, rememberProjects } from "../services/local-projects";
import { captionVersion } from "../services/caption-transfer";
import { changes as watchChanges } from "../services/watch";
import { ProjectBrief } from "./brief";
import { Access, Onboarding } from "./access";
import { LocalConnection, localProfile } from "./local-connection";
import { Logo } from "../components/logo";
import { Appearance } from "../components/appearance";
import React, { useState, useEffect, useRef } from "react";
import {
  GitBranch,
  Sun,
  AudioLines,
  Columns3,
  CalendarDays,
  GanttChartSquare,
  Files,
  Boxes,
  FlaskConical,
  Users,
  BrainCircuit,
  ListChecks,
  History,
  Settings,
  Search,
  Bell,
  ChevronsUpDown,
  Menu,
  ChevronDown,
  Layers3,
  RefreshCw,
  FileChartColumn,
  Inbox,
  X,
} from "../components/icons";
import {
  Context,
  Dialog,
  Field,
  Row,
  Save,
  type Modal,
  type State,
  type StandupReview,
} from "../components/ui";
import type { Project, Session } from "../services/contracts";
import { current, risks, open, uid, refSource, lead } from "../services/domain";
import { http } from "../services/http";
import { watchExtractions } from "../services/extraction-watch";
import { Today, Queue, Review } from "../features/review";
import { Work, TaskForm, Delegate, Replan } from "../features/work";
import { Records, RecordForm, Plan, Testing } from "../features/records";
import { Standups, Capture, Memory } from "../features/sources";
import { Admin, Profile, Invite } from "../features/admin";
const base = process.env.NEXT_PUBLIC_API_BASE || "/api";
const service = http(base);
const groups = [
  [
    "Workspace",
    ["Today", Sun],
    ["Standups", AudioLines],
    ["Approvals", ListChecks],
    ["Inbox", Inbox],
  ],
  [
    "Project",
    ["Board", Columns3],
    ["Calendar", CalendarDays],
    ["Timeline", GanttChartSquare],
    ["Requirements", Files],
    ["Design & ADRs", Boxes],
    ["Testing & release", FlaskConical],
    ["Team capacity", Users],
  ],
  [
    "Intelligence",
    ["Project brief", GitBranch],
    ["Memory & evidence", BrainCircuit],
    ["Reports", FileChartColumn],
    ["Audit & runs", History],
    ["Settings", Settings],
  ],
] as const;
export default function Workspace({
  home = "/",
  signIn = false,
}: {
  home?: string;
  signIn?: boolean;
}) {
  const [signedOut, exit] = useState(signIn);
  const [loading, loadingSet] = useState(false);
  const lock = useRef(false);
  const uncertain = useRef<{ payload: string; key: string } | null>(null);
  const [session, auth] = useState<Session>(),
    [p, set] = useState<Project>(),
    [page, to] = useState("Today"),
    [modal, show] = useState<Modal>(),
    [busy, wait] = useState(false),
    [message, msg] = useState(""),
    [mobile, toggle] = useState(false),
    [query, search] = useState(""),
    [name, rename] = useState("");
  const [review, rememberReview] = useState<StandupReview>();
  useEffect(() => {
    if (!review) return;
    if (
      !p ||
      p.id !== review.project ||
      p.me !== review.actor ||
      current(p)?.role !== "Owner" ||
      !p.sources.some(
        (s) =>
          s.consent &&
          refSource(s) === review.source &&
          !p.sources.some(
            (other) => other.id === s.id && other.revision > s.revision,
          ),
      )
    ) {
      rememberReview(undefined);
    }
  }, [p, review]);
  const request = useRef(0);
  const [hiddenProjects, setHiddenProjects] = useState<string[]>([]);
  const [approvalSource, focusSource] = useState("");
  const [focusCandidate, setFocusCandidate] = useState<string>();
  const go = (s: string, candidateId?: string) => {
    const batch = candidateId && s === "Approvals"
      ? p?.extractions?.find((item) => !item.stale &&
          item.candidates.some((candidate) => candidate.id === candidateId))
      : undefined;
    focusSource(batch?.source ?? "");
    setFocusCandidate(candidateId);
    to(s);
    show(undefined);
    toggle(false);
    window.scrollTo(0, 0);
  };
  async function load(id?: string, reset = false) {
    const ticket = ++request.current;
    try {
      msg("");
      loadingSet(true);
      const s = await service.session();
      if (ticket !== request.current) return;
      auth(s);
      const preferences = localProfile(base) ? localProjects(s.projects) : undefined;
      const target = id || preferences?.selected || s.projects[0]?.id;
      if (!target) {
        set(undefined);
        return;
      }
      const data = await service.load(target);
      if (ticket !== request.current) return;
      if (!current(data)) throw Error("Your membership is no longer active");
      if (preferences) {
        const hidden = preferences.hidden.filter((key) => key !== target);
        setHiddenProjects(hidden);
        rememberProjects(target, hidden);
      }
      set(data);
      uncertain.current = null;
      show(undefined);
      if (reset || current(data).role === "Observer")
        go(current(data).role === "Observer" ? "Reports" : "Today");
    } catch (e) {
      if (ticket === request.current) {
        set(undefined);
        msg((e as Error).message);
      }
    } finally {
      if (ticket === request.current) loadingSet(false);
    }
  }
  useEffect(() => {
    if (!signIn) load();
    const shortcut = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        search("");
        show({ name: "Search" });
      }
    };
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);
  const [watchScope, watch] = useState("");
  const scope =
    p && page === "Today" && !signedOut && lead(p) && !p.policy.paused
      ? p.id + "/" + p.me
      : "";
  const watchingBlockers = !!scope && scope === watchScope;
  useEffect(() => {
    if (!watchingBlockers) {
      if (watchScope) watch("");
      return;
    }
    if (!p || busy || modal || loading || uncertain.current) return;
    const ticket = request.current;
    const controller = new AbortController();
    let running = false;
    const timer = setInterval(async () => {
      if (
        running ||
        document.hidden ||
        lock.current ||
        ticket !== request.current
      )
        return;
      running = true;
      try {
        const next = await service.load(p.id, controller.signal);
        if (
          controller.signal.aborted ||
          lock.current ||
          ticket !== request.current
        )
          return;
        if (next.me !== p.me || next.id !== p.id || !current(next))
          throw Error("Scope changed");
        if (!lead(next)) {
          watch("");
          set(next);
          go(current(next).role === "Observer" ? "Reports" : "Today");
          return;
        }
        if (next.version < p.version) return;
        const changes = watchChanges(p, next);
        if (changes) msg(changes);
        set((prior) => (prior === p ? next : prior));
      } catch {
        if (!controller.signal.aborted && ticket === request.current) {
          watch("");
          msg(
            "Blocker monitoring stopped. Refresh to verify your project access.",
          );
        }
      } finally {
        running = false;
      }
    }, 30000);
    return () => {
      clearInterval(timer);
      controller.abort();
    };
  }, [p, watchingBlockers, watchScope, busy, modal, loading]);
  useEffect(() => {
    if (
      !p ||
      page !== "Approvals" ||
      busy ||
      modal ||
      loading ||
      signedOut ||
      p.policy.paused ||
      uncertain.current
    )
      return;
    const ticket = request.current;
    const controller = new AbortController();
    void watchExtractions(
      p,
      controller.signal,
      () => service.load(p.id, controller.signal),
      (next) => {
        if (ticket !== request.current || lock.current || !current(next))
          return;
        set((previous) =>
          previous === p
            ? {
                ...p,
                jobs: next.jobs,
                extractions: next.extractions,
              }
            : previous,
        );
      },
    ).then((reason) => {
      if (controller.signal.aborted || ticket !== request.current) return;
      if (reason === "changed")
        msg("The project changed. Refresh extraction to review the latest results.");
      if (reason === "timeout")
        msg("Extraction is still pending. Check Audit & runs or refresh extraction.");
    }).catch(() => {
      if (!controller.signal.aborted && ticket === request.current)
        msg("Automatic refresh stopped. Use Refresh extraction to retry.");
    });
    return () => controller.abort();
  }, [p, page, busy, modal, loading, signedOut]);
  useEffect(() => {
    if (
      message === "Changes saved" ||
      message === "Already recorded" ||
      message === "Source saved and local extraction queued"
    ) {
      const timer = setTimeout(() => msg(""), 3500);
      return () => clearTimeout(timer);
    }
  }, [message]);
  async function create() {
    try {
      const id = await service.create(
        name.trim(),
        Intl.DateTimeFormat().resolvedOptions().timeZone,
      );
      rename("");
      await load(id, true);
    } catch (e) {
      msg((e as Error).message);
    }
  }
  if (signedOut || message === "Please sign in again")
    return (
      <Access
        home={home}
        base={base}
        error={message}
        enter={(id) => {
          exit(false);
          load(id, true);
        }}
      />
    );
  async function respond(id: string, accept: boolean) {
    if (lock.current) return;
    lock.current = true;
    wait(true);
    try {
      const data = await service.respond(id, accept);
      await load(data.project, true);
    } catch {
      msg("Invitation unavailable. Refresh your session to check its status.");
    } finally {
      lock.current = false;
      wait(false);
    }
  }
  const pendingInvites = session?.pending?.map((i) => (
    <section key={i.id} className="subcard">
      <p>
        {i.project} · {i.role}
      </p>
      <button type="button" disabled={busy} onClick={() => respond(i.id, true)}>
        Accept invitation
      </button>
      <button
        type="button"
        disabled={busy}
        onClick={() => respond(i.id, false)}
      >
        Decline
      </button>
    </section>
  ));
  const newProject = (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        create();
      }}
    >
      <Field label="Project name" value={name} set={rename} required />
      <Save disabled={!name.trim()}>Create project</Save>
    </form>
  );
  if (!p || !session)
    return (
      <main className="welcome access">
        <section className="panel">
          <h1>ProjectBrain</h1>
          {pendingInvites}
          {message && !(session && !session.projects.length) ? (
            <>
              <p>{message}</p>
              {localProfile(base) ? (
                <LocalConnection retry={() => load()} />
              ) : (
                <div className="row">
                  <button onClick={() => load()}>Retry</button>
                  <a href="/signin">Sign in</a>
                </div>
              )}
            </>
          ) : session && !session.projects.length ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                create();
              }}
            >
              <h2>Create your first project</h2>
              <p>
                Add your own tasks, invite teammates or import a standup once
                your project is ready.
              </p>
              <Field label="Project name" value={name} set={rename} required />
              {message && <p role="alert">{message}</p>}
              <button disabled={!name.trim() || busy}>Create project</button>
            </form>
          ) : (
            "Opening workspace…"
          )}
        </section>
      </main>
    );
  function changeVisibility(id: string, hide: boolean) {
    if (!p || id === p.id || !localProfile(base)) return;
    const hidden = hide
      ? [...hiddenProjects, id]
      : hiddenProjects.filter((key) => key !== id);
    if (rememberProjects(p.id, hidden)) {
      setHiddenProjects(hidden);
      msg("");
    } else msg("Browser storage is unavailable. Project visibility is unchanged.");
  }
  const me = current(p),
    observer = me.role === "Observer",
    pending = p.proposals.filter(open).length,
    unread = risks(p).filter((x) => !p.read.includes(x)).length;
  const send: State["send"] = async (c, dest, origin) => {
    if (busy || lock.current || loading) return false;
    lock.current = true;
    wait(true);
    msg("");
    const ticket = ++request.current;
    try {
      const version = origin === "caption"
        ? await captionVersion(service, p, c, () => ticket === request.current)
        : p.version;
      const payload = JSON.stringify([p.id, version, c]);
      if (uncertain.current && uncertain.current.payload !== payload)
        throw Error(
          "Previous result unknown. Refresh before a different action.",
        );
      const key = uncertain.current?.key || uid();
      const next = await service
        .execute(p.id, version, c, key)
        .catch((error) => {
          if (
            error instanceof TypeError ||
            error.name === "TimeoutError" ||
            /Unavailable|Unconfirmed|timeout/i.test(error.message)
          )
            uncertain.current = { key, payload };
          throw error;
        });
      uncertain.current = null;
      if (ticket !== request.current) return false;
      set(next);
      show(undefined);
      if (dest) go(dest);
      if (dest === "Approvals") {
        if (c.type === "extract") focusSource(c.id);
        else if ((c.type === "meetings" || c.type === "checkins") && c.queueExtraction)
          focusSource(refSource({ id: c.source.id, revision: c.source.revision + 1 }));
      }
      msg(
        next.version === p.version
          ? "Already recorded"
          : (c.type === "meetings" || c.type === "checkins") &&
              c.queueExtraction
            ? "Source saved and local extraction queued"
            : "Changes saved",
      );
      return true;
    } catch (e) {
      msg((e as Error).message);
      return false;
    } finally {
      lock.current = false;
      wait(false);
    }
  };
  const modelCheck = async () => {
    if (!service.modelCheck || busy || lock.current || loading) return;
    if (uncertain.current) {
      msg("Previous result unknown. Refresh before running a model check.");
      return;
    }
    lock.current = true;
    wait(true);
    msg("");
    const ticket = ++request.current;
    try {
      const result = await service.modelCheck(p.id, "sarvam");
      const next = await service.load(p.id);
      if (ticket !== request.current) return;
      set(next);
      const reasons: Record<string, string> = {
        access_denied: "Check the API key and model access.",
        no_credit: "Check your Sarvam credit balance.",
        budget_exhausted: "Check the token, call and spending limits.",
        rate_limit: "Rate limit reached. Try again later.",
        timeout: "The request timed out. Check usage before retrying.",
        invalid: "The model response failed validation.",
      };
      msg(
        result.status === "complete"
          ? "Sarvam connected · JSON response validated"
          : "Sarvam check failed · " +
              (reasons[result.reason] ?? result.reason),
      );
    } catch (e) {
      if (ticket === request.current)
        msg(
          "Model check unconfirmed · refresh Audit & runs before retrying. " +
            (e as Error).message,
        );
    } finally {
      lock.current = false;
      wait(false);
    }
  };
  const actions = {
    focusCandidate,
    openSourceReview: (source: string) => {
      go("Approvals");
      focusSource(source);
    },
    watchingBlockers,
    watchBlockers: (enabled: boolean) => watch(enabled ? scope : ""),
    review:
      review?.project === p.id &&
      review.actor === p.me &&
      current(p).role === "Owner"
        ? review
        : undefined,
    rememberReview,
    service,
    p,
    send,
    go,
    busy,
    show: (m?: Modal) => {
      msg("");
      show(m);
    },

    refresh: () => load(p.id),
    modelCheck: service.modelCheck ? modelCheck : undefined,
  };
  const match = (x: string) => x.toLowerCase().includes(query.toLowerCase());
  const notice = message && (
    <button role="status" className="notice" onClick={() => msg("")}>
      {message} <X size={16} />
    </button>
  );
  const n = modal?.name;
  return (
    <Context.Provider value={actions}>
      <div className={mobile ? "shell expanded" : "shell"}>
        {mobile && (
          <button
            className="scrim"
            aria-label="Close navigation"
            onClick={() => toggle(false)}
          />
        )}
        <aside>
          <a href={home} className="brand" aria-label="ProjectBrain home">
            <Logo />
            ProjectBrain
          </a>
          <button className="switch" onClick={() => show({ name: "Projects" })}>
            <span className="project">
              <Layers3 size={17} />
            </span>
            {p.name}
            <ChevronsUpDown size={15} />
          </button>
          <nav>
            {groups.map(([label, ...items]) => (
              <React.Fragment key={label}>
                {!observer && <h4>{label}</h4>}
                {items.map(([text, Icon]) =>
                  (text === "Project brief" && (base !== "/api" || !lead(p))) ||
                  (observer &&
                    !["Reports", "Audit & runs"].includes(text)) ? null : (
                    <button
                      key={text}
                      aria-current={page === text ? "page" : undefined}
                      onClick={() => go(text)}
                    >
                      <Icon />
                      {text}
                      {text === "Approvals" && pending > 0 ? (
                        <b>{pending}</b>
                      ) : null}
                    </button>
                  ),
                )}
              </React.Fragment>
            ))}
          </nav>
          <button className="account" onClick={() => show({ name: "Account" })}>
            <span className="avatar">
              {me.name
                .split(" ")
                .map((x) => x[0])
                .join("")}
            </span>
            <span className="grow">
              {me.name}
              <small>
                {me.role} · {"Live"}
              </small>
            </span>
            <ChevronDown size={16} />
          </button>
        </aside>
        <main>
          <header>
            <button
              className="icon mobile"
              aria-label="Open navigation"
              onClick={() => toggle(true)}
            >
              <Menu />
            </button>
            <span className="grow">{page}</span>
            <button
              aria-label="Search"
              className="glass search"
              onClick={() => {
                search("");
                show({ name: "Search" });
              }}
            >
              <Search size={16} />
              <span>Search</span>
              <kbd>⌘ K</kbd>
            </button>
            <button
              className="glass icon"
              aria-label="Refresh"
              onClick={actions.refresh}
            >
              <RefreshCw size={16} />
            </button>
            <Appearance />
            {!observer && (
              <button
                className="glass icon bell"
                aria-label="Inbox"
                onClick={() => go("Inbox")}
              >
                <Bell size={18} />
                {!!unread && <i />}
              </button>
            )}
          </header>
          <div
            key={p.id + page + me.id}
            className={"content " + (page === "Today" ? "home" : "")}
          >
            {page !== "Today" && <h1>{page}</h1>}
            {(busy || loading) && (
              <div className="syncing" role="status">
                {loading
                  ? "Refreshing project…"
                  : "Saving and checking the result…"}
              </div>
            )}
            {p.connections?.some((c) => c.stale) && !observer && (
              <p className="warning" role="alert">
                Plane disconnected. The mirror is stale and task writes are
                paused. Reconnect in Settings.
              </p>
            )}
            {page === "Today" && !observer && <Onboarding />}
            {observer ? (
              <Admin page={page} />
            ) : page === "Today" ? (
              <Today />
            ) : page === "Approvals" ? (
              <Queue
                key={JSON.stringify([p.id, p.me, approvalSource])}
                initialSource={approvalSource}
              />
            ) : ["Board", "Calendar", "Timeline"].includes(page) ? (
              <Work page={page} />
            ) : ["Requirements", "Design & ADRs"].includes(page) ? (
              <Records page={page} />
            ) : page === "Testing & release" ? (
              <Testing />
            ) : page === "Standups" ? (
              <Standups />
            ) : page === "Project brief" && lead(p) && base === "/api" ? (
              <ProjectBrief
                key={JSON.stringify([p.id, p.me, p.version, p.policy.paused])}
              />
            ) : page === "Memory & evidence" ? (
              <Memory />
            ) : (
              <Admin page={page} />
            )}
          </div>
        </main>
        {!modal && notice}
        {modal && (
          <Dialog
            key={
              n +
              "-" +
              (modal.t?.id ||
                modal.a?.id ||
                modal.s?.id ||
                modal.m?.id ||
                modal.q?.id ||
                "")
            }
            title={n!}
          >
            {notice}
            {n === "Projects" ? (
              <>
                {pendingInvites}
                {session.projects.filter((x) => !hiddenProjects.includes(x.id)).map((x) => (
                  <div className="row" key={x.id}>
                    <div className="grow">
                      <Row title={x.name} sub={x.id === p.id ? "Current project" : undefined}
                        on={() => load(x.id, true)} />
                    </div>
                    {localProfile(base) && x.id !== p.id && (
                      <button type="button" aria-label={"Hide " + x.name}
                        onClick={() => changeVisibility(x.id, true)}>Hide</button>
                    )}
                  </div>
                ))}
                {localProfile(base) && (
                  <small>This browser remembers your last project. Hiding a project keeps its records and background settings.</small>
                )}
                {hiddenProjects.length > 0 && (
                  <details className="subcard">
                    <summary>Hidden on this browser ({hiddenProjects.length})</summary>
                    {session.projects.filter((x) => hiddenProjects.includes(x.id)).map((x) => (
                      <div className="between" key={x.id}>
                        <strong>{x.name}</strong>
                        <button type="button" aria-label={"Restore " + x.name}
                          onClick={() => changeVisibility(x.id, false)}>Restore</button>
                      </div>
                    ))}
                  </details>
                )}
                {newProject}
              </>
            ) : n === "Account" ? (
              <>
                {
                  <button
                    onClick={async () => {
                      try {
                        await service.signOut();
                        set(undefined);
                        auth(undefined);
                        show(undefined);
                        exit(true);
                      } catch {
                        msg("Sign out failed. Please retry.");
                      }
                    }}
                  >
                    Sign out
                  </button>
                }
              </>
            ) : n === "Search" ? (
              <>
                <Field label="Search this project" value={query} set={search} />
                {!observer && (
                  <>
                    {p.tasks
                      .filter((t) => match(t.title + t.id))
                      .map((t) => (
                        <Row
                          key={t.id}
                          title={t.title}
                          sub={t.id}
                          on={() => show({ name: "Task details", t })}
                        />
                      ))}
                    {p.artifacts
                      .filter((a) => match(a.title + a.body))
                      .map((a) => (
                        <Row
                          key={a.id + a.revision}
                          title={a.title}
                          sub={a.kind + " · v" + a.revision}
                          on={() => show({ name: a.kind, a })}
                        />
                      ))}
                  </>
                )}
                {p.reports
                  .filter((r) => (!observer || r.approved) && match(r.text))
                  .map((r) => (
                    <Row key={r.at} title={r.at} on={() => go("Reports")} />
                  ))}
              </>
            ) : modal.q ? (
              <Review item={modal.q} />
            ) : n === "Delegate" ? (
              <Delegate task={modal.t!} />
            ) : n === "Replan" ? (
              <Replan task={modal.t!} />
            ) : modal.t ? (
              <TaskForm task={modal.t} />
            ) : n === "Plan tasks" ? (
              <Plan item={modal.a!} />
            ) : modal.a ? (
              <RecordForm item={modal.a} />
            ) : modal.m ? (
              <Profile member={modal.m} />
            ) : n === "Invite member" ? (
              <Invite />
            ) : (
              <Capture source={modal.s} mode={n!} />
            )}
          </Dialog>
        )}
      </div>
    </Context.Provider>
  );
}
