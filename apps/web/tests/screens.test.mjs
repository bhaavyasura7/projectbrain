import test from "node:test";
import assert from "node:assert/strict";
import { buildSync } from "esbuild";
import { createRequire } from "node:module";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
const require = createRequire(import.meta.url);
const result = buildSync({
  stdin: {
    contents: `export * from './components/ui';export * from './features/access';export * from './features/operations';export * from './features/planning';export * from './features/verification';export * from './features/admin';export * from './features/review';export * from './features/sources';export * from './features/work';export * from './features/records';export * from './tests/support/fixtures'`,
    resolveDir: process.cwd(),
  },
  bundle: true,
  platform: "node",
  packages: "external",
  jsx: "automatic",
  format: "cjs",
  write: false,
});
const mod = { exports: {} };
new Function("module", "require", result.outputFiles[0].text)(mod, require);
const ui = mod.exports;
const render = (component, p, props) =>
  renderToStaticMarkup(
    React.createElement(
      ui.Context.Provider,
      { value: { p } },
      React.createElement(ui[component], props),
    ),
  );
for (const [component, page, expected] of [
  ["Today", "", "Needs your review"],
  ["Queue", "", "Extend onboarding"],
  ["Standups", "", "Source history"],
  ...["Board", "Calendar", "Timeline"].map((x) => ["Work", x, "New task"]),
  ["Records", "Requirements", "Passwordless"],
  ["Records", "Design & ADRs", "device-bound"],
  ["Testing", "", "Release checklist"],
  ["Memory", "", "Project memory"],
  ...["Reports", "Inbox", "Audit & runs", "Settings", "Team capacity"].map(
    (x, i) => [
      "Admin",
      x,
      [
        "Saved reports",
        "Notifications",
        "Agent runs",
        "Integrations",
        "Declared availability",
      ][i],
    ],
  ),
])
  test("render " + component + " " + page, () => {
    assert.ok(render(component, ui.seed(), { page }).includes(expected));
    assert.ok(render(component, ui.empty("empty"), { page }).length);
  });
test("dates shared across views", () => {
  const p = ui.seed();
  p.tasks[0].date = p.tasks[3].date;
  for (const page of ["Board", "Calendar", "Timeline"])
    assert.match(render("Work", p, { page }), /Build onboarding/);
});
test("observer report and audit omit draft and private details", () => {
  const p = ui.seed();
  p.me = p.members[4].id;
  p.reports.push({
    text: "Private",
    approved: false,
    at: new Date().toISOString(),
  });
  assert.doesNotMatch(render("Admin", p, { page: "Reports" }), /Private/);
  assert.doesNotMatch(
    render("Admin", p, { page: "Audit & runs" }),
    /synthetic project/,
  );
});
test("dialog contents render", () => {
  const p = ui.seed();
  for (const [name, props] of Object.entries({
    Review: { item: p.proposals[0] },
    TaskForm: { task: p.tasks[0] },
    Delegate: { task: p.tasks[2] },
    Replan: { task: p.tasks[1] },
    RecordForm: { item: p.artifacts[0] },
    Plan: { item: p.artifacts[0] },
    Profile: { member: p.members[0] },
    Invite: {},
    Capture: { mode: "Check-in" },
  }))
    assert.ok(render(name, p, props).length);
});
for (const [component, props, expected] of [
  ["Access", { home: "/", base: "/api" }, "/api/auth/login"],
  ["Graph", {}, "Dependency graph"],
  ["Operations", {}, "Usage and recovery"],
  ["SegmentEditor", { text: "09:30 Priya: Update" }, "Map speaker"],
  ["ScopeMap", {}, "Traceability"],
  ["Allocation", {}, "Plan assignments"],
])
  test("Extended surface · " + component + " · " + expected, () => {
    const p = ui.seed();
    p.connections = [{ name: "Audio transcription", enabled: true }];
    p.jobs = [
      { id: "1", source: "Plane write", status: "Unknown", attempts: 1 },
    ];
    assert.ok(render(component, p, props).includes(expected));
  });

test("Only live owners see Sarvam and no live role sees the fake gateway", () => {
  const p = ui.seed();
  const markup = () =>
    renderToStaticMarkup(
      React.createElement(
        ui.Context.Provider,
        {
          value: { p, modelCheck: async () => {}, busy: false },
        },
        React.createElement(ui.Operations),
      ),
    );
  p.me = p.members.find((m) => m.role === "Owner").id;
  assert.match(markup(), /<button[^>]*disabled[^>]*>Test Sarvam/);
  p.policy = { ...p.policy, monthly_inr: 1, sarvamApproved: true, paused: false };
  p.runs = [{model:"sarvam-105b",prompt:"connection-check-v2",calls:1,result:"complete: validated_output",tokens:103,latency:55}];
  assert.match(markup(), /Response validated.*103 tokens/);
  p.runs.unshift({...p.runs[0], prompt:"standup-lines-v2", tokens:189});
  assert.match(markup(), /Standup analysis.*189 tokens/);
  assert.doesNotMatch(markup(), /103 tokens/);
  assert.doesNotMatch(markup(), /fake model/i);
  assert.match(markup(), /<button>Test Sarvam/);
  p.me = p.members.find((m) => m.role === "Lead").id;
  assert.doesNotMatch(markup(), /Test Sarvam/);
  assert.doesNotMatch(markup(), /Run fake model check/);
  p.me = p.members.find((m) => m.role === "Developer").id;
  assert.doesNotMatch(markup(), /Run fake model check/);
});

test("live replan is explicit about single-task approval", () => {
  const p = ui.seed();
  const markup = renderToStaticMarkup(
    React.createElement(
      ui.Context.Provider,
      { value: { p } },
      React.createElement(ui.Replan, { task: p.tasks[0] }),
    ),
  );
  assert.match(markup, /Only this task will change on approval/);
  assert.doesNotMatch(markup, /Propose date changes|Propose downstream changes/);
  assert.match(markup, /Shift successors/);
  assert.match(markup, /Ask lead/);
  assert.match(markup, /Propose date change/);
});

test("live manual test-result form labels unverified evidence", () => {
  const p = ui.seed();
  const item = ui.make("Test result");
  const markup = renderToStaticMarkup(
    React.createElement(
      ui.Context.Provider,
      { value: { p } },
      React.createElement(ui.RecordForm, { item }),
    ),
  );
  assert.match(markup, /Test outcome/);
  assert.match(markup, /not verified CI or task completion/);
});

test("live worker controls expose queued checks and bounded retry", () => {
  const p = ui.seed();
  p.jobs = [
    {
      id: "retry",
      source: "diagnostic",
      status: "Queued",
      detail: "Retry scheduled",
      attempts: 1,
      retryable: true,
    },
    {
      id: "dead",
      source: "diagnostic",
      status: "Failed",
      detail: "Dead letter",
      attempts: 3,
      deadLetter: true,
    },
  ];
  const html = renderToStaticMarkup(
    React.createElement(
      ui.Context.Provider,
      { value: { p } },
      React.createElement(ui.Operations),
    ),
  );
  assert.match(html, /Queue worker check/);
  assert.match(html, /Retry now/);
  assert.match(html, /Retained for review/);
  assert.doesNotMatch(html, /Simulate a failure/);
});

test("live extraction review renders exact evidence without task mutation controls", () => {
  const p = ui.seed();
  p.extractions = [
    {
      source: "SU-1@1",
      jobId: "job",
      method: "local-rules-v1",
      stale: false,
      rejected: 0,
      truncated: false,
      abstainReason: null,
      candidates: [
        {
          id: "candidate",
          kind: "done",
          reviewRevision: 0,
          reviewHash: "a".repeat(64),
          actions: ["clarify", "reject", "record", "propose"],
          reviews: [],
          line: 1,
          start: 0,
          end: 20,
          quote: "PB-1 finished tests",
          speaker: "Maya",
          time: "09:30:00",
          task: "PB-1",
          taskRevision: 1,
          due: null,
          condition: null,
          status: "Pending review",
          reasons: ["Reported completion is not verified completion"],
        },
      ],
    },
  ];
  const markup = renderToStaticMarkup(
    React.createElement(
      ui.Context.Provider,
      { value: { p } },
      React.createElement(ui.ExtractionReview),
    ),
  );
  assert.match(markup, /Standup extraction candidates/);
  assert.match(markup, /PB-1 finished tests/);
  assert.match(markup, /Reported completion is not verified completion/);
  assert.match(markup, /do not change tasks/);
  assert.match(markup, /Human review action/);
  assert.match(markup, /Save human review/);
  assert.doesNotMatch(markup, />Approve</);
});

test("live memory search displays contested assertion and original citation", () => {
  const p = ui.seed();
  p.memoryClaims = [{id:"claim-1", subject:"Database choice",value:"PostgreSQL",source:"SU-1@1",line:1,start:0,end:20,quote:"Maya: Use PostgreSQL",at:"2026-12-25T00:00:00Z",status:"Contested",rationale:"Reviewed"}];
  const markup = renderToStaticMarkup(React.createElement(ui.Context.Provider,{value:{p}},React.createElement(ui.Memory)));
  assert.match(markup,/Database choice/);
  assert.match(markup,/Contested/);
  assert.match(markup,/Maya: Use PostgreSQL/);
});

test("live capacity profile separates consent declaration and verification", () => {
  const p=ui.seed();
  const member=p.members.find(m=>m.id===p.me);
  member.consent=true;
  member.verified=false;
  const markup=renderToStaticMarkup(React.createElement(ui.Context.Provider,{value:{p}},React.createElement(ui.Profile,{member})));
  assert.match(markup,/Save declaration/);
  assert.match(markup,/Verify declaration/);
  assert.doesNotMatch(markup,/Profile reviewed/);
});

test("live scope plan review presents draft-only approval", () => {
  const p=ui.seed();
  p.scopePlans=[{id:"plan-1",hash:"a".repeat(64),status:"Pending",source:"REQ-1@1",items:[{...p.tasks[0],owner:"",date:"",status:"Draft",hours:null}],coverage:1,expires:"2027-01-01",rationale:null}];
  const markup=renderToStaticMarkup(React.createElement(ui.Context.Provider,{value:{p}},React.createElement(ui.Queue)));
  assert.match(markup,/Approve scope plan/);
  assert.match(markup,/unassigned, undated Draft tasks only/);
});
test("live allocation uses backend eligibility and exposes proposal generation", () => {
  const p=ui.seed();
  p.allocationOptions=[{id:p.tasks[0].id,candidates:[{owner:p.me,reason:"Missing verified skills"}]}];
  const markup=renderToStaticMarkup(React.createElement(ui.Context.Provider,{value:{p}},React.createElement(ui.Admin,{page:"Team capacity"})));
  assert.match(markup,/Missing verified skills/);
  assert.match(markup,/Generate assignment proposals/);
});

test("live workspace has no signed fixture replay form", () => {
  assert.equal(ui.SignedReplay, undefined);
});

test("standup review scopes AI controls and restores exact cited suggestions", () => {
  const p = ui.seed();
  const source = {id:"SU-1", revision:1, text:"Unknown: Plan to build the parser", consent:true,
    date:"2026-12-26",at:"2026-12-26T09:00:00Z",author:p.me,kind:"meetings"};
  p.sources = [source];
  const review = {project:p.id, actor:p.me, source:"SU-1@1", start:1, end:1,
    response:{status:"complete", rejected:0, items:[{title:"Build the parser", line:1,
      task:null, quote:source.text, kind:"planned", reasons:[]}]}};
  const markup = (source) => renderToStaticMarkup(React.createElement(ui.Context.Provider,
    {value:{p, service:{analyze:async()=>{}}, review}},
    React.createElement(ui.Capture,{source,mode:source?"Review source":"New standup"})));
  p.me = p.members.find(m=>m.role==="Owner").id;
  assert.match(markup(), /Start listening/);
  assert.match(markup(source), /Preview selected lines/);
  assert.match(markup(source), /Draft task/);
  assert.match(markup(source), /Propose for memory/);
  assert.doesNotMatch(markup(source), /Analyze with Sarvam/);
  p.extractions = [{ source:"SU-1@1", candidates:[], stale:false }];
  assert.match(markup(source), /Review extraction/);
  assert.doesNotMatch(markup(source), /Queue local extraction/);
  p.me = p.members.find(m=>m.role==="Lead").id;
  assert.doesNotMatch(markup(source), /Preview selected lines/);
});

test("Approvals follows the exact applied standup and shows pending and answered questions",()=>{
 const p=ui.empty("QA");
 const quote="QA: PB-1 is blocked.";
 p.tasks=[{id:"PB-1",title:"Demo",revision:2,status:"Blocked",owner:"",date:"",deps:[]}];
 p.sources=[{id:"SU",revision:1,text:quote,consent:true}];
 const c={id:"a",line:1,start:0,end:quote.length,kind:"blocker",task:"PB-1",taskRevision:1,quote,status:"Stale",reasons:[]};
 p.extractions=[{source:"SU@1",method:"local",candidates:[c]}];
 p.proposals=[{id:"q",source:"SU@1",status:"Applied",task:"PB-1",expected:1,patch:{status:"Blocked"},evidence:{candidateId:"a",sourceKey:"SU",sourceRevision:1,line:1,start:0,end:quote.length,kind:c.kind,quote}}];
 p.notes=[{task:"PB-1",question:"When will data arrive?"}];
 const markup=()=>renderToStaticMarkup(React.createElement(ui.Context.Provider,{value:{p}},React.createElement(ui.Queue)));
 const waiting=markup();
 assert.match(waiting,/Standup action plan/);
 assert.match(waiting,/Applied · original statement/);
 assert.match(waiting,/When will data arrive/);
 assert.doesNotMatch(waiting,/Post question to inbox/);
 p.notes[0].answer="Ready for verification";
 assert.match(markup(),/Ready for verification/);
 p.sources[0].consent=false;
 assert.doesNotMatch(markup(),/Standup action plan/);
});

test("live controls expose retention purge, run reconciliation, and integration forms", () => {
  const p = ui.seed();
  p.capabilities = [
    { name: "Google free/busy", available: true, enabled: true, action: "calendar" },
    { name: "Browser clip", available: true, enabled: true, action: "capture" },
    { name: "Meeting bot", available: true, enabled: true, action: "meeting" },
    { name: "GitHub App", available: true, enabled: true, scope: "read-only webhook & PR/CI evidence", description: "GH", action: "configure", hosted: false },
    { name: "Plane", available: true, enabled: true, scope: "scoped work-item mirror & guarded sync", description: "Plane", action: "configure", hosted: true },
    { name: "Khoj", available: true, enabled: true, scope: "project-scoped read-only semantic bridge", description: "Khoj", action: "configure", hosted: false },
  ];
  p.githubRepo = "acme/app";
  p.githubActivity = {
    repository: "acme/app",
    htmlUrl: "https://github.com/acme/app",
    defaultBranch: "main",
    private: false,
    description: "Demo repository",
    syncedAt: "2026-12-26T12:00:00Z",
    commits: [{ sha: "abcdef1234567", message: "Init PB-1", author: "Asha", date: "2026-12-26T10:00:00Z" }],
    pulls: [],
    runs: [],
  };
  const service = {
    retentionPreview: async () => ({}),
    retentionPurge: async () => ({}),
    reconcileRuns: async () => ({ reconciled: 0, run_ids: [] }),
    bindGithub: async () => ({}),
    syncGithub: async () => ({ status: "synced", repository: "acme/app", evidence_recorded: 1, summary: p.githubActivity }),
    planeCheck: async () => ({}),
    planeSync: async () => ({}),
    planeReconcile: async () => ({}),
    khojSearch: async () => ({ matches: [] }),
  };
  const settings = renderToStaticMarkup(React.createElement(ui.Context.Provider, { value: { p, service } }, React.createElement(ui.Admin, { page: "Settings" })));
  assert.match(settings, /Preview expired sources/);
  assert.match(settings, /Purge expired sources/);
  assert.match(settings, /Bind repository/);
  assert.match(settings, /Sync now/);
  assert.match(settings, /Init PB-1/);
  assert.match(settings, /Push task to Plane/);
  assert.match(settings, /Search via Khoj/);
  assert.match(settings, /Replace my busy times/);
  assert.match(settings, /Save busy times/);
  assert.match(settings, /Review captions/);
  assert.match(settings, /No bot will join/);
  assert.match(settings, /Record consent/);
  assert.match(settings, /Only start and end times are sent/);
  const testing = renderToStaticMarkup(React.createElement(ui.Context.Provider, { value: { p, service } }, React.createElement(ui.Testing)));
  assert.match(testing, /GitHub repository/);
  assert.match(testing, /Bind repository/);
  const ops = renderToStaticMarkup(React.createElement(ui.Context.Provider, { value: { p, service } }, React.createElement(ui.Operations)));
  assert.match(ops, /Reconcile stalled runs/);
});

test("live leads see assignment previews and opt-in delivery watch", () => {
  const p = ui.seed();
  p.assignmentPreview = true;
  const value = { p, watchBlockers() {}, service: { previewAllocation() {} } };
  const render = (component) => renderToStaticMarkup(
    React.createElement(ui.Context.Provider, { value }, React.createElement(component)),
  );
  assert.match(render(ui.Allocation), /Preview assignments/);
  assert.match(render(ui.Today), /Watch on Today/);
  value.watchingBlockers = true;
  assert.match(render(ui.Today), /Stop watching/);
  p.members.find((member) => member.id === p.me).role = "Developer";
  assert.equal(render(ui.Allocation), "");
  assert.doesNotMatch(render(ui.Today), /Stop watching/);
});

test("Today surfaces linked work and Approvals opens a specific commitment with the matching owner", () => {
  const p = ui.seed();
  const quote = "Rohan: I will implement PB-8.";
  const text = "Maya: PB-7 is blocked.\n" + quote;
  const task = { title: "Implement export", revision: 1, status: "Draft", owner: "",
    start: "2027-01-04", date: "2027-01-06", deps: [], skills: "API", hours: 4 };
  p.tasks = [{ ...task, id: "PB-7" }, { ...task, id: "PB-8" }];
  p.sources = [{ id: "SU", revision: 1, text, consent: true }];
  p.proposals = [];
  p.extractions = [{ source: "SU@1", candidates: text.split("\n").map((line, i) => ({
    id: "c" + i, line: i + 1, kind: i ? "commitment" : "blocker", task: p.tasks[i].id,
    taskRevision: 1, speaker: i ? "Rohan" : "Maya", quote: line, status: "Pending review",
    reasons: [], reviewHash: "abc", actions: i ? ["commit"] : ["propose"],
  })) }];
  p.allocationOptions = [{ id: "PB-8", candidates: [{ owner: p.members[2].id, reason: "" }] }];
  const draw = (component) => renderToStaticMarkup(React.createElement(ui.Context.Provider,
    { value: { p, focusCandidate: "c1", service: {} } }, React.createElement(component)));
  assert.match(draw(ui.Today), /2 standup updates/);
  assert.doesNotMatch(draw(ui.Today), /Your review queue is clear/);
  assert.doesNotMatch(draw(ui.Queue), /Confirm commitment and propose assignment/);
  p.standupAssignments = true;
  const queue = draw(ui.Queue);
  assert.match(queue, /Confirm commitment and propose assignment/);
  assert.match(queue, /Suggested from the speaker/);
  assert.match(queue, /selected="">Rohan Mehta/);
});
test("production screens never expose simulated accounts or replay controls", () => {
  const p = ui.empty("Project");
  for (const [component, props] of [
    ["Access", {home: "/", base: "/api"}], ["Operations", {}],
    ["Admin", {page:"Settings"}], ["Standups", {}], ["Memory", {}],
  ]) {
    assert.doesNotMatch(render(component, p, props), /Choose demo|Reset demo|Simulate a failure|Load sample|fixture replay|Atlas Mobile/i);
  }
});

test("new work surfaces exact evidence, current memory, duplicate warnings and background controls", () => {
  const p = ui.empty("Project");
  p.deliveryAgent = false;
  const quote = "Ravi: I will build the billing export tomorrow.";
  const decision = "Maya: We decided to encrypt billing exports.";
  p.sources = [{id:"SU",revision:1,text:quote+"\n"+decision,consent:true}];
  p.extractions = [{source:"SU@1", candidates:[{id:"new", kind:"commitment",line:1,
    quote,suggestedTitle:"Build the billing export",speaker:"Ravi",reviewHash:"hash",
    actions:["commit","draft"],reasons:[],status:"Needs clarification"}]}];
  p.memoryClaims = [{id:"m",status:"Current",subject:"Billing exports",value:"Encrypt files",
    quote:decision,line:2,source:"SU@1"}];
  const today = render("Today",p);
  assert.match(today,/Review new task/);
  assert.match(today,/Enable and check now/);
  const queue = render("Queue",p);
  assert.match(queue,/Approve and create draft/);
  assert.match(queue,/Encrypt files/);
  p.tasks = [{id:"PB-2",title:"Build the billing export!",status:"Draft",deps:[]}];
  assert.match(render("Queue",p),/existing task has the same title/);
  p.sources[0].consent = false;
  assert.doesNotMatch(render("Queue",p),/Approve and create draft/);
});

test("Approvals opens the saved transcript and limits Sarvam to current owner evidence", () => {
  const p = ui.seed();
  const s = {id:"meeting", revision:1, consent:true, kind:"meetings", date:"2026-12-27",
    text:["Needs a decision", ...Array(8).fill("Update")].join("\n"), author:p.me};
  p.sources = [s];
  const candidate = { id:"c", line:1, quote:"Needs a decision", status:"Needs clarification",
    kind:"clarification", reasons:[], actions:[], start:0, end:16 };
  p.extractions = [{source:"meeting@1", candidates:[candidate], method:"local-rules-v1"}];
  const show = () => renderToStaticMarkup(React.createElement(ui.Context.Provider,
    { value: { p, service: { analyze: async () => assert.fail("No automatic model request") } } },
    React.createElement(ui.Queue, { initialSource:"meeting@1" })));
  const html = show();
  assert.match(html, /Read original transcript/);
  assert.match(html, /Lines needing clarification/);
  assert.match(html, /Next lines/);
  assert.match(html, /Analyze standup with Sarvam/);
  p.sources.push({...s, revision:2});
  assert.doesNotMatch(show(), /Analyze standup with Sarvam/);
  p.sources.pop();
  p.members.find(m => m.id === p.me).role = "Lead";
  assert.doesNotMatch(show(), /Analyze standup with Sarvam/);
});
