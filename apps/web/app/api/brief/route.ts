import { persistentSearch } from "../../../services/vector-search.ts";
import type { NextRequest } from "next/server";
import type { Project, Session } from "../../../services/contracts.ts";
import { searchBrief } from "../../../services/brief.ts";
import { lead } from "../../../services/domain.ts";

const reply = (status: number, data: unknown = null) =>
  Response.json(data, {
    status,
    headers: { "Cache-Control": "private, no-store" },
  });
export async function POST(req: NextRequest) {
  const origin = process.env.PROJECTBRAIN_API_ORIGIN?.replace(/\/$/, "");
  const session = req.cookies.get("pb_session")?.value;
  if (!origin) return reply(503);
  if (!session) return reply(401);
  if (req.headers.get("origin") !== req.nextUrl.origin) return reply(403);
  if (
    !req.headers.get("content-type")?.startsWith("application/json") ||
    Number(req.headers.get("content-length")) > 4096
  )
    return reply(422);
  const body = await req.json().catch(() => null);
  if (
    typeof body?.project !== "string" ||
    !/^[-\w]{1,100}$/.test(body.project) ||
    typeof body.query !== "string" ||
    !body.query.trim() ||
    body.query.length > 240 ||
    !Number.isSafeInteger(body.version)
  )
    return reply(422);
  const get = (path: string) =>
    fetch(origin + path, {
      headers: { cookie: "pb_session=" + encodeURIComponent(session) },
      redirect: "error",
      cache: "no-store",
      signal: AbortSignal.any([req.signal, AbortSignal.timeout(3000)]),
    });
  try {
    const auth = await get("/auth");
    if (!auth.ok) return reply(auth.status);
    const user: Session = await auth.json();
    if (!user.csrf || user.csrf !== req.headers.get("x-csrf-token"))
      return reply(403, { code: "stale_session" });
    if (!user.projects.some((p) => p.id === body.project)) return reply(403);
    const res = await get("/projects/" + body.project);
    if (!res.ok) return reply(res.status);
    const p: Project = await res.json();
    if (p.id !== body.project || !lead(p)) return reply(403);
    if (p.version !== body.version || p.me !== body.actor) return reply(409);
    const local =
      process.env.NODE_ENV === "development" ||
      process.env.PB_LOCAL_EMBED === "1";
    const embedUrl =
      process.env.PB_EMBED_URL?.trim() || "http://127.0.0.1:11434/api/embed";
    const embedModel =
      process.env.PB_EMBED_MODEL?.trim() || "nomic-embed-text";
    const parsedMax = Number(process.env.PB_EMBED_MAX_RECORDS || "64");
    const maxEmbedRecords =
      Number.isInteger(parsedMax) && parsedMax >= 1 && parsedMax <= 256
        ? parsedMax
        : 64;
    async function embed(input: string[]): Promise<number[][]> {
      const result = await fetch(embedUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          model: embedModel,
          input,
          truncate: true,
        }),
        redirect: "error",
        cache: "no-store",
        signal: AbortSignal.any([req.signal, AbortSignal.timeout(8500)]),
      });
      if (!result.ok) throw Error("Embedding unavailable");
      return (await result.json()).embeddings;
    }
    let denied = 0;
    const response = await searchBrief(
      p,
      body.query,
      !local
        ? undefined
        : async (input) => {
            if (!p.vectorSearch || process.env.PB_VECTOR_SEARCH === "0")
              return embed(input);
            return persistentSearch(
              input,
              embed,
              async (batch) => {
                const result = await fetch(
                  origin + "/projects/" + p.id + "/brief/vectors",
                  {
                    method: "POST",
                    headers: {
                      cookie: "pb_session=" + encodeURIComponent(session!),
                      origin: req.nextUrl.origin,
                      "x-csrf-token": user.csrf,
                      "Content-Type": "application/json",
                    },
                    body: JSON.stringify({ ...batch, version: p.version }),
                    redirect: "error",
                    cache: "no-store",
                    signal: AbortSignal.any([
                      req.signal,
                      AbortSignal.timeout(3500),
                    ]),
                  },
                );
                if (!result.ok) {
                  denied = result.status;
                  throw Error("Vector request failed");
                }
                return (await result.json()).scores;
              },
              embedModel,
            );
          },
      maxEmbedRecords,
    );
    return denied ? reply(denied) : reply(200, response);
  } catch {
    return reply(503);
  }
}
