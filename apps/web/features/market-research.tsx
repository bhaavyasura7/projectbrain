import { useEffect, useRef, useState } from "react";
import { useApp } from "../components/ui";
import { Search, ArrowUpRight } from "../components/icons";
import { latest, ref, current } from "../services/domain";
import type { Artifact, Kind } from "../services/contracts";
import {
  discover,
  experiments,
  prefix,
  report,
  type Finding,
} from "../services/research";
import { BriefAnswer } from "./brief-answer";

type SearchRun = {
  topic: string;
  tag: string;
  date: string;
  groups: Awaited<ReturnType<typeof discover>>;
};

export function MarketResearch({ make }: { make: (kind: Kind) => Artifact }) {
  const { p, show } = useApp();
  const [topic, setTopic] = useState("");
  const [tag, setTag] = useState("");
  const [run, setRun] = useState<SearchRun>();
  const [picked, pick] = useState<Finding[]>([]);
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  const docs = latest(p.artifacts)
    .filter((a) => a.kind === "Document" && a.title.startsWith(prefix))
    .reverse();
  const ideas = experiments(picked);
  function edit(a: Artifact) {
    show({ name: a.kind, a });
  }
  async function search() {
    if (busy || p.policy.paused) return;
    const task = new AbortController();
    controller.current = task;
    wait(true);
    fail("");
    try {
      const groups = await discover(topic, tag, task.signal);
      if (task.signal.aborted) return;
      if (groups.every((g) => g.error))
        throw Error(groups.map((g) => g.channel + " · " + g.error).join(" "));
      setRun({
        topic: topic.trim(),
        tag: tag.trim(),
        date: new Date().toISOString(),
        groups,
      });
      pick([]);
    } catch (e) {
      if (!task.signal.aborted) fail((e as Error).message);
    } finally {
      if (!task.signal.aborted) wait(false);
    }
  }
  return (
    <details className="panel market">
      <summary>
        Market research ·{" "}
        {docs.length ? docs.length + " saved" : "Explore similar products"}
      </summary>
      <h2>What have others tried?</h2>
      <p>
        Search GitHub projects and Hacker News comments by keyword. Add a DEV
        tag to browse blog posts by tag alone. Only the text you enter here goes
        to those sites.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void search();
        }}
      >
        <label>
          Public keywords
          <input
            required
            minLength={3}
            maxLength={90}
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            disabled={busy}
            placeholder="Problem or product category"
          />
        </label>
        <label>
          DEV tag · optional
          <input
            maxLength={32}
            value={tag}
            onChange={(e) => setTag(e.target.value)}
            disabled={busy}
            placeholder="Without #"
          />
        </label>
        <button className="primary" disabled={busy || p.policy.paused}>
          <Search size={16} />
          {busy ? "Searching…" : "Search public sources"}
        </button>
      </form>
      {p.policy.paused && <p>Research is paused by project policy.</p>}
      {error && <p role="alert">{error}</p>}
      {run && (
        <>
          <p role="status">
            Results for “{run.topic}” {run.tag && " · #" + run.tag} · Choose up
            to four excerpts. A new search replaces this selection.
          </p>
          {run.groups.map(({ channel, items, error }) => (
            <details key={channel} className="market-group">
              <summary>
                {channel} ·{" "}
                {error ||
                  (items.length ? items.length + " results" : "No matches")}
              </summary>
              {items.map((item) => {
                const selected = picked.indexOf(item);
                return (
                  <article key={item.url}>
                    <input
                      type="checkbox"
                      aria-label={"Include " + item.title}
                      disabled={busy || (selected < 0 && picked.length >= 4)}
                      checked={selected >= 0}
                      onChange={() =>
                        pick(
                          selected < 0
                            ? [...picked, item]
                            : picked.filter((x) => x !== item),
                        )
                      }
                    />
                    <div>
                      <a
                        href={item.url}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        {item.title} <ArrowUpRight size={14} />
                      </a>
                      <small>
                        {[
                          selected >= 0 ? "S" + (selected + 1) : "",
                          channel === "GitHub" && item.date
                            ? "Pushed " + item.date
                            : item.date,
                          item.metric,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </small>
                      <p>{item.excerpt}</p>
                    </div>
                  </article>
                );
              })}
            </details>
          ))}
          {picked.length > 0 && (
            <section className="market-ideas">
              <h3>What to test next · {picked.length}/4 selected</h3>
              <p>
                These ideas come from keywords in your selection. Check the
                original context before drawing conclusions about demand.
              </p>
              {ideas.map((idea) => (
                <p key={idea.title}>
                  <strong>
                    {idea.title} · {idea.refs.map((i) => "S" + i).join(", ")}
                  </strong>
                  <br />
                  {idea.action}
                </p>
              ))}
              {!ideas.length && (
                <p>
                  No clear theme matched. Compare how each alternative solves
                  the problem and interview users about what still takes effort.
                </p>
              )}
              <button
                disabled={busy}
                onClick={() =>
                  edit({
                    ...make("Document"),
                    ...report(run.topic, run.tag, picked, run.date),
                  })
                }
              >
                Review research document
              </button>
            </section>
          )}
        </>
      )}
      {docs.length > 0 && <h3>Saved research</h3>}
      {docs.map((doc) => (
        <details key={ref(doc)} className="market-group">
          <summary>
            {doc.title.slice(prefix.length)} ·{" "}
            {doc.approved ? "Approved" : "Draft"}
          </summary>
          <p style={{ whiteSpace: "pre-wrap" }}>{doc.body}</p>
          {doc.source.split("\n").map((line, i) => {
            const m =
              /^\[S([1-4])\] (https:\/\/(?:dev\.to|github\.com|news\.ycombinator\.com)\/[^\s\\]+)(.*)$/.exec(
                line,
              );
            return m ? (
              <p key={i}>
                <a href={m[2]} target="_blank" rel="noopener noreferrer">
                  S{m[1]} · {m[2]}
                </a>
                {m[3]}
              </p>
            ) : (
              <p key={i}>{line}</p>
            );
          })}
          <div className="row">
            <button onClick={() => edit(doc)}>Review document</button>
            <button
              onClick={() =>
                edit({
                  ...make("Requirement"),
                  source: ref(doc),
                  links: [ref(doc)],
                })
              }
            >
              Draft linked requirement
            </button>
          </div>
          {!doc.approved ? (
            <p>
              Approve the reviewed document to make it available to the project
              owner for AI analysis.
            </p>
          ) : (
            current(p).role === "Owner" && (
              <BriefAnswer
                key={ref(doc)}
                hits={[
                  {
                    kind: "artifact",
                    key: ref(doc),
                    label: "Document · " + ref(doc),
                    text: doc.body,
                    title: doc.title,
                  },
                ]}
                query="Based on the public excerpts, suggest one feature to test, one risk and one customer interview question. Treat suggestions as hypotheses. Cite the excerpt behind each idea."
                open={() => edit(doc)}
                draft={(text, quote) =>
                  edit({
                    ...make("Requirement"),
                    title: text.slice(0, 200),
                    body: text + "\n\nEvidence to verify · “" + quote + "”",
                    links: [ref(doc)],
                    source: ref(doc) + " · “" + quote + "”",
                  })
                }
              />
            )
          )}
        </details>
      ))}
    </details>
  );
}
