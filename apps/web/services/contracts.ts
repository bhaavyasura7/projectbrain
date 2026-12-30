export const roles = ["Owner", "Lead", "Developer", "QA", "Observer"] as const;
export type Role = (typeof roles)[number];
export const stages = [
  "Draft",
  "Backlog",
  "In progress",
  "In review",
  "Blocked",
  "Done",
] as const;
export type Stage = (typeof stages)[number];
export type Member = {
  verifiedBy?: string;
  id: string;
  name: string;
  role: Role;
  skills: string;
  hours: number;
  reserved: number;
  from: string;
  to: string;
  consent: boolean;
  verified: boolean;
  revision: number;
  active: boolean;
};
export type Task = {
  id: string;
  title: string;
  criteria: string;
  labels: string;
  skills: string;
  hours: number | null;
  priority: string;
  status: Stage;
  start: string;
  date: string;
  owner: string;
  deps: string[];
  requirement: string;
  requirementRevision?: number;
  revision: number;
};
export const kinds = [
  "Requirement",
  "ADR",
  "Document",
  "Test case",
  "Test result",
  "Definition of done",
  "Milestone",
  "Claim",
  "Commitment",
] as const;
export type Kind = (typeof kinds)[number];
export type Artifact = {
  outcome?: "Pass" | "Fail" | "Blocked";
  due?: string;
  owner?: string;
  condition?: string;
  resolved?: boolean;
  alternatives?: string;
  supersedes?: string;
  id: string;
  kind: Kind;
  title: string;
  body: string;
  source: string;
  links: string[];
  revision: number;
  approved: boolean;
  at: string;
  author: string;
};
export type Evidence = {
  origin?: string;
  repository?: string;
  sequence?: number;
  project?: string;
  commit?: string;
  run?: string;
  check?: string;
  criterion?: string;
  test?: string;
  reviewer?: string;
  id: string;
  task: string;
  revision: number;
  kind: string;
  detail: string;
  outcome: string;
  at: string;
  scope: string;
};
export type Source = {
  kind?: "meetings" | "checkins";
  id: string;
  text: string;
  date: string;
  revision: number;
  at: string;
  author: string;
  consent: boolean;
};
export type Proposal = {
  impact?: {task:string; revision:number; before:string; after:string; deps:string[]; assigned:boolean}[];

  assignment?: boolean;
  evidence?: {
    candidateId: string;
    kind: string;
    sourceKey: string;
    sourceRevision: number;
    sourceHash: string;
    line: number;
    start: number;
    end: number;
    quote: string;
  };
  before?: Partial<Task>;
  parent?: string;
  rationale?: string;
  guards?: { task: string; revision: number; date: string }[];
  record?: Artifact;
  id: string;
  title: string;
  task: string;
  patch: Partial<Task>;
  revision: number;
  expected: number;
  reason: string;
  source: string;
  quote: string;
  status:
    | "Pending"
    | "Needs clarification"
    | "Awaiting acceptance"
    | "Applying"
    | "Applied"
    | "Failed"
    | "Unknown"
    | "Rejected"
    | "Stale"
    | "Expired"
    | "Superseded";
  expires: string;
  profile?: number;
  approver?: string;
  hash: string;
  remove?: boolean;
};
export type Policy = {
  calls: number;
  tokens: number;
  runCalls: number;
  runTokens: number;
  monthly_inr: number;
  sarvamApproved?: boolean;
  retention: number;
  paused: boolean;
};
export type Connection = {
  name: string;
  scope: string;
  enabled: boolean;
  stale: boolean;
  hosted: boolean;
};
export type Job = {
  deadLetter?: boolean;
  retryable?: boolean;
  id: string;
  status: "Queued" | "Running" | "Failed" | "Unknown" | "Complete";
  source: string;
  attempts: number;
  detail: string;
};
export type MemoryClaim = {
  id: string;
  subject: string;
  value: string;
  source: string;
  line: number;
  start: number;
  end: number;
  quote: string;
  at: string;
  status: "Proposed" | "Current" | "Contested" | "Historical" | "Rejected";
  rationale: string | null;
};
export type MemorySearch = {
  status: "known" | "unknown";
  claims: MemoryClaim[];
};
export type CandidateAction = "draft" |
  "clarify" | "reject" | "record" | "propose" | "commit" | "resolve";
export type CandidateReview = {
  revision: number;
  action: CandidateAction;
  note: string;
  reviewer: string;
  at: string;
  owner: string | null;
  due: string | null;
  condition: string | null;
  proposalId: string | null;
};
export type StandupCommitment = {
  id: string;
  source: string;
  quote: string;
  owner: string;
  ownerName: string;
  due: string;
  condition: string | null;
  status: "Open" | "Resolved" | "Stale" | "Needs clarification";
  note: string;
};
export type ExtractionCandidate = {
  id: string;
  kind:
    | "decision"
    | "commitment"
    | "done"
    | "planned"
    | "blocker"
    | "clarification";
  line: number;
  start: number;
  end: number;
  quote: string;
  speaker: string | null;
  time: string | null;
  task: string | null;
  taskRevision: number | null;
  due: string | null;
  condition: string | null;
  status:
    | "Pending review"
    | "Needs clarification"
    | "Stale"
    | "Rejected"
    | "Recorded"
    | "Proposed"
    | "Committed"
    | "Resolved";
  reviewRevision?: number;
  reviewHash?: string;
  suggestedTitle?: string | null;
  actions?: CandidateAction[];
  reviews?: CandidateReview[];
  reasons: string[];
};
export type ExtractionBatch = {
  source: string;
  jobId: string;
  method: string;
  stale: boolean;
  abstainReason: string | null;
  rejected: number;
  truncated: boolean;
  candidates: ExtractionCandidate[];
};
export type ScopePlan = {
  id: string;
  hash: string;
  status: "Pending" | "Applied" | "Rejected" | "Stale" | "Expired";
  source: string;
  items: Task[];
  coverage: number;
  expires: string;
  rationale: string | null;
};
export type AllocationPreview = {
  preview: string;
  selected: { total: number; high: number };
  baseline: { total: number; high: number };
  complete: boolean;
  deferred: number;
  assignments: { task: string; owner: string }[];
  unassigned: { task: string; reason: string }[];
};
export type GitHubActivity = {
  repository: string;
  htmlUrl: string;
  defaultBranch: string;
  private: boolean;
  description: string;
  syncedAt: string;
  commits: { sha: string; message: string; author: string; date: string }[];
  pulls: {
    number?: number;
    title: string;
    state: string;
    merged: boolean;
    sha: string;
    ref: string;
  }[];
  runs: {
    id: string;
    name: string;
    status: string;
    conclusion: string;
    sha: string;
    branch: string;
  }[];
};
export type Project = {
  assignmentPreview?: boolean;
  standupAssignments?: boolean;
  deliveryAgent?: boolean;
  assignmentWatch?: boolean;
  digestHour?: number | null;
  deliveryChecked?: string | null;
  vectorSearch?: boolean;
  githubRepo?: string;
  githubActivity?: GitHubActivity;
  findings?: string[];
  currentReport?: string;
  scopePlans?: ScopePlan[];
  assignmentRisks?: { task: string; reason: string }[];
  allocationOptions?: {
    id: string;
    candidates: { owner: string; reason: string }[];
  }[];
  extractions?: ExtractionBatch[];
  commitments?: StandupCommitment[];
  recordings?: { id: string; name: string; expires: string }[];
  connections?: Connection[];
  jobs?: Job[];
  access?: { code: string; email: string; role: Role }[];
  notes?: { automatic?: boolean; revision?: number; id?: string; task: string; question: string; author: string; answer?: string }[];
  usage?: { spent: number; calls: number; tokens: number };
  capabilities?: Capability[];
  id: string;
  name: string;
  zone: string;
  version: number;
  me: string;
  members: Member[];
  profiles: Member[];
  invitations: string[];
  tasks: Task[];
  history: Task[];
  artifacts: Artifact[];
  memoryClaims?: MemoryClaim[];
  sources: Source[];
  proposals: Proposal[];
  events: Evidence[];
  verification?: {
    task: string;
    revision: number;
    checks: { label: string; passed: boolean }[];
  }[];
  policy: Policy;
  read: string[];
  reports: { at: string; text: string; approved: boolean }[];
  audit: { at: string; actor: string; action: string }[];
  runs: {
    at: string;
    model: string;
    prompt: string;
    tokens: number;
    calls: number;
    latency: number;
    retries: number;
    result: string;
  }[];
  agenda: { time: string; title: string; detail: string }[];
};
export type Session = {
  pending?: { id: string; project: string; role: Role }[];
  projects: { id: string; name: string }[];
  csrf: string;
};
export type Command =
  | { type: "deliveryAgent"; enabled: boolean; assignments?: boolean; digestHour?: number | null }
  | { type: "jobCheck" }
  | { type: "autoAllocate"; preview?: string }
  | { type: "triage"; items: { task: string; revision: number; question: string }[] }
  | {
      type: "capacityDeclare";
      revision: number;
      skills: string;
      hours: number;
      reserved: number;
      starts: string;
      ends: string;
      consent: boolean;
    }
  | { type: "profileReview"; id: string; revision: number; approve: boolean }
  | {
      type: "memoryClaim";
      source: string;
      line: number;
      subject: string;
      value: string;
    }
  | {
      type: "memoryReview";
      id: string;
      action: "approve" | "reject";
      note: string;
      supersedes?: string;
    }
  | {
      type: "candidateReview";
      draft?: {title:string;start:string;date:string;hours:number|null};
      proposeAssignment?: boolean;
      id: string;
      revision: number;
      hash: string;
      action: CandidateAction;
      note: string;
      owner?: string;
      due?: string;
      condition?: string;
    }
  | {
      type: "invitationActions";
      action: "revoke";
      code: string;
    }
  | { type: "questions"; id?: string; task: string; question: string; answer?: string }
  | { type: "recovery"; id: string; action: "retry" }
  | { type: "tasks"; task: Task; remove?: boolean }
  | {
      type: "proposals";
      op: "approve" | "accept" | "reject" | "edit" | "rebuild";
      id: string;
      revision: number;
      hash: string;
      target?: string;
      patch?: Partial<Task>;
      reason?: string;
      record?: Artifact;
    }
  | { type: "plans"; items: Task[]; source: string }
  | {
      type: "planReview";
      id: string;
      hash: string;
      action: "approve" | "reject";
      note: string;
    }
  | { type: "delegations"; id: string; owner: string; previous?: string; commitment?: string }
  | {
      type: "replans";
      id: string;
      date: string;
      option: string;
      deps?: string[];
    }
  | {
      type:
        | "requirements"
        | "adrs"
        | "documents"
        | "tests"
        | "milestones"
        | "memory"
        | "trace";
      item: Artifact;
    }
  | { type: "meetings" | "checkins"; source: Source; queueExtraction?: boolean }
  | { type: "extract"; id: string }
  | { type: "profiles" | "availability" | "members"; member: Member }
  | { type: "invitations"; email: string; role: Role }
  | { type: "budget"; policy: Policy }
  | { type: "purge"; id: string }
  | { type: "notifications"; ids: string[] }
  | { type: "reports"; approve?: string }
  | { type: "evidence"; item: Evidence }
  | {
      type: "integrations";
      adapter: string;
      enabled: boolean;
      scope: string;
      hosted?: boolean;
    };
export type Capability = {
  name: string;
  available: boolean;
  enabled: boolean;
  scope: string;
  description: string;
  action:
    | "configure"
    | "transcribe"
    | "import"
    | "export"
    | "capture"
    | "meeting"
    | "digest"
    | "calendar";
  hosted?: boolean;
};
export type ModelCheckResult = {
  run_id: string;
  status: "complete" | "manual" | "cached";
  reason: string;
  model: string | null;
};
export type AnalysisInput = {
  start: number;
  end: number;
  expected_version: number;
  preview?: string;
  consent?: boolean;
};
export type AnalysisItem = {
  question?: string;
  line: number;
  title: string;
  kind: string;
  quote: string;
  task: string | null;
  due: string | null;
  reasons: string[];
};
export type AnalysisResult = {
  preview: string;
  lines: { line: number; text: string }[];
  tokens: number;
} | {
  run_id: string;
  status: string;
  reason: string;
  items: AnalysisItem[];
  rejected: number;
};
export interface WorkspaceService {
  meetingSessions?(project: string, signal?: AbortSignal): Promise<{
    configured: boolean;
    autoReview?: boolean;
    sessions: import("./meetings").Meeting[];
  }>;
  meetingAction?(project: string, command: import("./meetings").MeetingCommand): Promise<import("./meetings").Meeting>;
  previewAllocation?(project: string, version: number, signal: AbortSignal): Promise<AllocationPreview>;
  answer?(project: string, body: import("./brief").AnswerRequest): Promise<import("./brief").AnswerResult>;
  brief?(project: string, actor: string, version: number, query: string, signal: AbortSignal): Promise<import("./brief").Brief>;
  analyze?(project: string, source: string, input: AnalysisInput): Promise<AnalysisResult>;
  memorySearch?(
    project: string,
    query: string,
    asOf: string,
  ): Promise<MemorySearch>;
  modelCheck?(project: string, provider: "sarvam"): Promise<ModelCheckResult>;
  reconcileRuns?(
    project: string,
    maxAgeSeconds?: number,
  ): Promise<{ reconciled: number; run_ids: string[] }>;
  retentionPreview?(project: string): Promise<{
    project_id: string;
    cutoff: string;
    dry_run: boolean;
    expired_count: number;
    candidates: { source_key: string; revision: number; date: string }[];
    purged: string[];
  }>;
  retentionPurge?(
    project: string,
    expectedVersion: number,
  ): Promise<{
    retention: {
      project_id: string;
      cutoff: string;
      dry_run: boolean;
      expired_count: number;
      purged: string[];
    };
    project: Project;
  }>;
  bindGithub?(
    project: string,
    repository: string,
  ): Promise<{ repository: string; bound_at: string }>;
  syncGithub?(
    project: string,
    repository?: string,
    token?: string,
  ): Promise<{
    status: string;
    repository: string;
    evidence_recorded: number;
    summary: GitHubActivity;
  }>;
  planeCheck?(project: string): Promise<{
    healthy: boolean;
    stale: boolean;
    reason: string;
    updated_at: string;
  }>;
  planeSync?(
    project: string,
    task: string,
    workspace?: string,
  ): Promise<{ status: string; task: string; external_id?: string; reason?: string }>;
  planeReconcile?(
    project: string,
    task: string,
    appliedRemotely: boolean,
    externalId?: string,
  ): Promise<{ status: string; task: string; external_id?: string }>;
  khojSearch?(
    project: string,
    query: string,
  ): Promise<{
    project: string;
    matches: {
      kind: string;
      id: string;
      title?: string;
      quote?: string;
      source?: string;
    }[];
  }>;
  calendarIcs?(project: string): Promise<Blob>;
  digestText?(project: string): Promise<string>;
  session(): Promise<Session>;
  respond(id: string, accept: boolean): Promise<{ project?: string }>;
  deleteRecording(project: string, id: string): Promise<void>;
  create(name: string, zone: string): Promise<string>;
  load(project: string, signal?: AbortSignal): Promise<Project>;
  execute(
    project: string,
    version: number,
    command: Command,
    key: string,
  ): Promise<Project>;
  export(project: string): Promise<Blob>;
  extension(
    project: string,
    capability: Capability,
    input: FormData,
  ): Promise<Blob>;
  signOut(): Promise<void>;
}
