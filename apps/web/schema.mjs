import ts from "typescript";
import fs from "node:fs";
const src = ts.createSourceFile(
  "contracts.ts",
  fs.readFileSync("services/contracts.ts", "utf8"),
  ts.ScriptTarget.Latest,
  true,
);
const schemas = {},
  paths = {},
  ref = (name) => ({ $ref: "#/components/schemas/" + name });
const object = (properties, required = Object.keys(properties)) => ({
  type: "object",
  properties,
  required,
});
const string = { type: "string" },
  integer = { type: "integer" };
function schema(t) {
  if (ts.isTypeLiteralNode(t))
    return object(
      Object.fromEntries(t.members.map((m) => [m.name.text, schema(m.type)])),
      t.members.filter((m) => !m.questionToken).map((m) => m.name.text),
    );
  if (ts.isArrayTypeNode(t))
    return { type: "array", items: schema(t.elementType) };
  if (ts.isLiteralTypeNode(t))
    return { const: JSON.parse(t.literal.getText()) };
  if (ts.isUnionTypeNode(t)) return { oneOf: t.types.map(schema) };
  if (ts.isTypeReferenceNode(t))
    return t.typeName.text === "Partial"
      ? { ...schemas.Task, required: [] }
      : ref(t.typeName.text);
  if (["number", "boolean", "string"].includes(t.getText()))
    return { type: t.getText() };
  throw Error(t.getText());
}
for (const node of src.statements) {
  if (ts.isVariableStatement(node)) {
    const d = node.declarationList.declarations[0];
    schemas[{ roles: "Role", stages: "Stage", kinds: "Kind" }[d.name.text]] = {
      type: "string",
      enum: d.initializer.expression.elements.map((x) => x.text),
    };
  }
  if (ts.isTypeAliasDeclaration(node) && !(node.name.text in schemas))
    schemas[node.name.text] = schema(node.type);
}
const json = (schema) => ({ "application/json": { schema } });
function route(path, method, output, input, media) {
  const params = Array.from(path.matchAll(/\{(.*?)\}/g), (m) => ({
    in: "path",
    name: m[1],
    required: true,
    schema: string,
  }));
  if (method === "post")
    for (const name of ["X-CSRF-Token", "Idempotency-Key"])
      params.push({ in: "header", name, required: true, schema: string });
  const entry = {
    parameters: params,
    responses: {
      [output ? 200 : 204]: {
        description: "Success",
        ...(output
          ? { content: media ? { [media]: { schema: output } } : json(output) }
          : {}),
      },
      default: { description: "401, 403, 404, 409 or 422" },
    },
  };
  if (input)
    entry.requestBody = {
      required: true,
      content: media
        ? { "multipart/form-data": { schema: input } }
        : json(input),
    };
  (paths[path] ??= {})[method] = entry;
}
const root = "/projects/{project}";
const sessionId = { type: "string", format: "uuid" };
const timestamp = { type: ["string", "null"] };
schemas.MeetingSession = object({
  session: sessionId,
  delivery: { enum: ["pending", "saved", "manual"] }, source: string,
  host: string,
  created: { type: "string", format: "date-time" },
  state: { enum: ["joining", "waiting", "admitted", "capturing", "leaving", "processing",
    "finished", "failed", "unconfirmed", "deleted"] },
  segments: { type: "array", items: object({
    start: timestamp, end: timestamp, speaker: string, text: string,
  }) },
}, ["session", "host", "created", "state"]);
route(root + "/meeting-sessions", "post", {
  oneOf: [ref("MeetingSession"), object({
    configured: { type: "boolean" }, autoReview: { type: "boolean" },
    sessions: { type: "array", items: ref("MeetingSession") },
  })],
}, {
  oneOf: [
    object({ action: { const: "list" } }),
    object({ action: { const: "join" }, session: sessionId, url: string,
      consent: { const: true }, approve_cost: { const: true }, auto_review: { type: "boolean" } },
      ["action", "session", "url", "consent", "approve_cost"]),
    object({ action: { enum: ["status", "leave", "import", "cancel_delivery"] }, session: sessionId }),
    object({ action: { const: "delete" }, session: sessionId, consent: { const: true } }),
  ],
});
paths["/auth/login"] = {
  get: {
    responses: {
      302: { description: "Redirect to configured identity provider" },
    },
  },
};
route("/auth", "get", ref("Session"));
route(
  "/auth/invitations/{invite}",
  "post",
  object({ project: string }, []),
  object({ accept: { type: "boolean" } }),
);
route(root + "/recordings/{recording}/purge", "post", null, object({}));
route("/auth/logout", "post", null, object({}));
route(
  "/projects",
  "post",
  object({ id: string }),
  object({ name: string, zone: string }),
);
route(root, "get", ref("Project"));
const previewPath = root + "/allocation-preview";
route(previewPath, "get", ref("AllocationPreview"));
paths[previewPath].get.parameters.push({
  in: "query", name: "version", required: true, schema: {type: "integer", minimum: 1},
});
route(root + "/memory", "get", ref("MemorySearch"));
paths[root + "/memory"].get.parameters.push(
  { in: "query", name: "q", schema: string },
  { in: "query", name: "as_of", schema: { type: "string", format: "date" } },
  { in: "query", name: "k", schema: { type: "integer", minimum: 1, maximum: 100 } },
);
route(root + "/standups/{source_ref}/analysis", "post", ref("AnalysisResult"), ref("AnalysisInput"));
route(root + "/runs/{job}", "get", object({ status: string }));
route(
  root + "/runs/check",
  "post",
  ref("ModelCheckResult"),
  object({
    operation: { enum: ["extraction", "planning"] },
    provider: { enum: ["sarvam"] },
  }, ["provider"]),
);
// A synthetic diagnostic is explicitly triggered, not a replayable domain command.
paths[root + "/runs/check"].post.parameters.find(
  (p) => p.name === "Idempotency-Key",
).required = false;
route(root + "/export", "get", {}, null, "application/octet-stream");
route(root + "/calendar.ics", "get", string, null, "text/calendar");
route(root + "/digest", "get", string, null, "text/plain");
route(
  root + "/runs/reconcile",
  "post",
  object({ reconciled: integer, run_ids: { type: "array", items: string } }),
  object({ max_age_seconds: integer }, []),
);
route(
  root + "/retention/preview",
  "post",
  object({
    project_id: string,
    cutoff: string,
    dry_run: { type: "boolean" },
    expired_count: integer,
    purged: { type: "array", items: string },
  }),
  object({}, []),
);
route(
  root + "/retention/purge",
  "post",
  object({ project: ref("Project") }),
  object({ expected_version: integer }),
);
route(
  root + "/integrations/github/bind",
  "post",
  object({ repository: string, bound_at: string }),
  object({ repository: string }),
);
route(
  root + "/integrations/github/sync",
  "post",
  object({
    status: string,
    repository: string,
    evidence_recorded: integer,
    summary: ref("GitHubActivity"),
  }),
  object({ repository: string, token: string }, []),
);
route(
  root + "/integrations/plane/check",
  "post",
  object({ healthy: { type: "boolean" }, stale: { type: "boolean" }, reason: string, updated_at: string }),
  object({}, []),
);
route(
  root + "/integrations/plane/sync",
  "post",
  object({ status: string, task: string }),
  object({ task: string, workspace: string }, ["task"]),
);
route(
  root + "/integrations/plane/reconcile",
  "post",
  object({ status: string, task: string }),
  object({ task: string, applied_remotely: { type: "boolean" }, external_id: string }, ["task", "applied_remotely"]),
);
route(root + "/integrations/khoj/search", "get", object({ project: string }));
paths[root + "/integrations/khoj/search"].get.parameters.push({
  in: "query", name: "q", required: true, schema: string,
});
route(
  root + "/integrations/{name}/{action}",
  "post",
  {},
  object(
    {
      file: { type: "string", format: "binary" },
      input: string,
      consent: string,
    },
    [],
  ),
  "application/octet-stream",
);
for (const variant of schemas.Command.oneOf) {
  const kind = variant.properties.type;

  for (const { const: name } of kind.oneOf || [kind]) {
    const routes =
      name === "jobCheck"
        ? ["jobs/check"]
        : name === "candidateReview"
          ? ["candidates/{candidate}/review"]
          : name === "extract"
            ? ["standups/{source}/extract"]
            : name === "proposals"
              ? variant.properties.op.oneOf.map(
                  (x) => "proposals/{proposal}/" + x.const,
                )
              : name === "requirements"
                ? [name, "requirements/{requirement}/versions"]
                : [name];
    for (const suffix of routes)
      route(
        root + "/" + suffix,
        "post",
        { oneOf: [ref("Project"), object({ job: string })] },
        object({
          expected_version: integer,
          command: {
            ...variant,
            properties: { ...variant.properties, type: { const: name } },
          },
        }),
      );
  }
}
fs.writeFileSync(
  "../../contracts/web.openapi.json",
  JSON.stringify(
    {
      openapi: "3.1.0",
      info: { title: "ProjectBrain proposed web facade", version: "0.3.0" },
      paths,
      components: { schemas },
    },
    null,
    2,
  ),
);
