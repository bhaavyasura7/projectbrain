import React, { createContext, useContext, useEffect, useRef } from "react";
import {
  ArrowRight,
  X,
  ChevronLeft,
  ChevronRight,
  Check,
} from "./icons";
import type {
  Project,
  Command,
  Task,
  Proposal,
  Artifact,
  Source,
  Member,
} from "../services/contracts";
export type Modal = {
  name: string;
  t?: Task;
  q?: Proposal;
  a?: Artifact;
  s?: Source;
  m?: Member;
};
export type StandupReview = {
  focusLine?: number;
  project: string;
  actor: string;
  source: string;
  start: number;
  end: number;
  response: Extract<import("../services/contracts").AnalysisResult, { items: unknown }>;
};
export type State = {
  watchingBlockers?: boolean;
  watchBlockers?: (enabled: boolean) => void;
  review?: StandupReview;
  rememberReview?: (value?: StandupReview) => void;
  service: import("../services/contracts").WorkspaceService;
  p: Project;
  go: (page: string, candidateId?: string) => void;
  focusCandidate?: string;
  openSourceReview: (source: string) => void;
  show: (m?: Modal) => void;
  send: (c: Command, destination?: string, origin?: "caption") => Promise<boolean>;
  busy: boolean;

  refresh: () => void;
  modelCheck?: () => Promise<void>;
};
export const Context = createContext<State>(null!);
export const useApp = () => useContext(Context);
export function Dialog({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  const { show } = useApp();
  const r = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = r.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog ref={r} onCancel={() => show()} aria-label={title}>
      <div className="between">
        <h2>{title}</h2>
        <button aria-label="Close" className="icon" onClick={() => show()}>
          <X />
        </button>
      </div>
      <div className="dialog-body">{children}</div>
    </dialog>
  );
}
export function Panel({
  title,
  link,
  children,
  action,
}: {
  title: string;
  link?: string;
  children: React.ReactNode;
  action?: React.ReactNode;
}) {
  const { go } = useApp();
  return (
    <section className="panel">
      <div className="between">
        <h2>{title}</h2>
        {action ||
          (link && (
            <button className="text" onClick={() => go(link)}>
              View all <ArrowRight size={15} />
            </button>
          ))}
      </div>
      {children}
    </section>
  );
}
export function Tabs({
  options,
  value,
  set,
}: {
  options: readonly string[];
  value: string;
  set: (s: string) => void;
}) {
  return (
    <div className="row tabs">
      {options.map((x) => (
        <button
          key={x}
          aria-pressed={x === value}
          className={x === value ? "selected" : ""}
          onClick={() => set(x)}
        >
          {x}
        </button>
      ))}
    </div>
  );
}
export function Row({
  title,
  sub,
  on,
  children,
}: {
  title: string;
  sub?: string;
  on?: () => void;
  children?: React.ReactNode;
}) {
  return (
    <button className="line" onClick={on} disabled={!on}>
      <span className="grow">
        <strong>{title}</strong>
        {sub && <small>{sub}</small>}
      </span>
      {children}
      {on && <ChevronRight size={16} />}
    </button>
  );
}
export function Field({
  label,
  value,
  set,
  options,
  type = "text",
  required = false,
}: {
  label: string;
  value: string | number;
  set: (v: string) => void;
  options?: (string | [string, string])[];
  type?: string;
  required?: boolean;
}) {
  const props = {
    value,
    required,
    onChange: (
      e: React.ChangeEvent<
        HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
      >,
    ) => set(e.target.value),
  };
  return (
    <label>
      {label}
      {options ? (
        <select {...props}>
          {options.map((x) => {
            const [v, l] = typeof x === "string" ? [x, x] : x;
            return (
              <option key={v} value={v}>
                {l}
              </option>
            );
          })}
        </select>
      ) : type === "area" ? (
        <textarea {...props} />
      ) : (
        <input {...props} type={type} min={type === "number" ? 0 : undefined} />
      )}
    </label>
  );
}
export const Empty = ({ text = "Nothing here yet" }: { text?: string }) => (
  <p className="empty">{text}</p>
);
export const stamp = (s: string) =>
  new Date(s).toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
export const pretty = (s: string) =>
  s
    ? new Date(s + "T12:00").toLocaleDateString("en-GB", {
        day: "numeric",
        month: "short",
      })
    : "Unknown";
export function Save({
  children = "Save changes",
  disabled = false,
}: {
  children?: React.ReactNode;
  disabled?: boolean;
}) {
  const { busy } = useApp();
  return (
    <button className="primary" type="submit" disabled={busy || disabled}>
      {busy ? "Saving…" : children}
    </button>
  );
}
export const person = (p: Project, id: string) =>
  p.members.find((x) => x.id === id)?.name || "Unassigned";

export type StepItem = {
  label: string;
  caption?: string;
  valid?: boolean;
  error?: string;
  content: React.ReactNode;
};

/** Multi-step dialog form shell with step validation and themed progress bar. */
export function Stepper({
  steps,
  step,
  setStep,
  onSubmit,
  submitLabel = "Save changes",
  submitDisabled = false,
  canSubmitAny = false,
  footerLeft,
}: {
  steps: StepItem[];
  step: number;
  setStep: (n: number) => void;
  onSubmit?: () => void;
  submitLabel?: string;
  submitDisabled?: boolean;
  canSubmitAny?: boolean;
  footerLeft?: React.ReactNode;
}) {
  const { busy } = useApp();
  const [notice, warn] = React.useState("");
  const idx = Math.min(Math.max(step, 0), Math.max(steps.length - 1, 0));
  const current = steps[idx];
  const last = idx >= steps.length - 1;
  const firstInvalid = steps.findIndex((s) => s.valid === false);

  const goTo = (target: number) => {
    if (target === idx) return;
    if (target > idx && current?.valid === false) {
      warn(current.error || "Complete this step before continuing.");
      return;
    }
    warn("");
    setStep(target);
  };

  const next = () => {
    if (current?.valid === false) {
      warn(current.error || "Complete this step before continuing.");
      return;
    }
    warn("");
    setStep(Math.min(steps.length - 1, idx + 1));
  };

  const saveNow = () => {
    if (firstInvalid !== -1) {
      const bad = steps[firstInvalid];
      warn(bad.error || "Complete all required fields before saving.");
      setStep(firstInvalid);
      return;
    }
    warn("");
    onSubmit?.();
  };

  const alert =
    notice && (current?.valid === false || firstInvalid !== -1) ? notice : "";

  const body = (
    <>
      {steps.length > 1 && (
        <div className="stepper" role="navigation" aria-label="Form steps">
          {steps.map((s, i) => {
            const done = i < idx && s.valid !== false;
            return (
              <button
                key={s.label + i}
                type="button"
                className={"step-tab" + (done ? " done" : "")}
                aria-current={i === idx ? "step" : undefined}
                onClick={() => goTo(i)}
              >
                <span className="step-num">
                  {done ? <Check size={14} /> : i + 1}
                </span>
                <span className="grow">
                  <strong>{s.label}</strong>
                  {s.caption && <small>{s.caption}</small>}
                </span>
              </button>
            );
          })}
        </div>
      )}
      {current?.content}
      {alert && (
        <p className="warning step-alert" role="alert">
          {alert}
        </p>
      )}
      <div className="step-footer">
        <div className="row">
          {idx > 0 && (
            <button
              type="button"
              onClick={() => {
                warn("");
                setStep(idx - 1);
              }}
            >
              <ChevronLeft size={16} /> Back
            </button>
          )}
          {footerLeft}
          {steps.length > 1 && (
            <span className="step-count">
              Step {idx + 1} of {steps.length}
            </span>
          )}
        </div>
        <div className="row">
          {onSubmit && !last && canSubmitAny && (
            <button
              type="button"
              disabled={busy || submitDisabled}
              onClick={saveNow}
            >
              {busy ? "Saving…" : submitLabel}
            </button>
          )}
          {!last ? (
            <button type="button" className="primary" onClick={next}>
              Continue <ChevronRight size={16} />
            </button>
          ) : (
            onSubmit && (
              <Save disabled={submitDisabled}>{submitLabel}</Save>
            )
          )}
        </div>
      </div>
    </>
  );

  return onSubmit ? (
    <form
      className="step-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (!last) next();
        else saveNow();
      }}
    >
      {body}
    </form>
  ) : (
    <div className="step-form">{body}</div>
  );
}
