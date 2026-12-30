import test from "node:test";
import assert from "node:assert/strict";
import {
  discover,
  endpoints,
  experiments,
  findings,
  report,
} from "../services/research.ts";

test("public keywords stay in fixed search endpoints, DEV receives only the tag", () => {
  const urls = endpoints("team & planning", "Productivity").map(
    ([, url]) => new URL(url),
  );
  assert.deepEqual(
    urls.map((x) => x.hostname),
    ["api.github.com", "hn.algolia.com", "dev.to"],
  );
  assert.equal(urls[1].searchParams.get("query"), "team & planning");
  assert.equal(urls[2].searchParams.get("tag"), "productivity");
  assert.ok(!urls[2].href.includes("planning"));
  assert.equal(endpoints("design", "").length, 2);
  for (const text of ["a@b.com", "https://example.org", "sk_test", "   "])
    assert.throws(() => endpoints(text, ""));
  assert.throws(() => endpoints("design", "news&tag=bad"));
});

test("discard spoofed sources, deduplicate links and keep comments as plain text", () => {
  const row = {
    title: "Software",
    url: "https://dev.to/team/tool",
    description: "setup",
  };
  assert.equal(
    findings("DEV", [
      row,
      row,
      { ...row, url: "https://dev.to.evil.com/post" },
      { ...row, url: "javascript:void(0)" },
    ]).length,
    1,
  );
  const [comment] = findings("Hacker News", {
    hits: [
      {
        objectID: "123",
        story_title: "Planning",
        comment_text: "<p>Setup</p> is slow",
      },
    ],
  });
  assert.equal(comment.excerpt, "Setup is slow");
  assert.equal(comment.url, "https://news.ycombinator.com/item?id=123");
  assert.ok(!comment.metric);
});

test("one unavailable site does not hide other results", async (t) => {
  t.mock.method(globalThis, "fetch", async (url, opts) => {
    assert.equal(opts.credentials, "omit");
    assert.equal(opts.referrerPolicy, "no-referrer");
    assert.equal(opts.redirect, "error");
    return url.includes("github.com")
      ? new Response(null, { status: 429 })
      : Response.json({
          hits: [
            { objectID: "12", story_title: "Teams", comment_text: "slow sync" },
          ],
        });
  });
  const [a, b] = await discover("teams", "", new AbortController().signal);
  assert.match(a.error, /limited/);
  assert.equal(b.items.length, 1);
});

test("draft retains exact source URLs, reproducible theme references and all four preview IDs", () => {
  const items = findings("GitHub", {
    items: Array.from({ length: 5 }, (_, i) => ({
      full_name: "test/" + i + "x".repeat(100),
      html_url: "https://github.com/test/" + i,
      description: (i === 1 ? "cost" : "offline") + " design ".repeat(70),
    })),
  });
  assert.throws(() => report("test", "", items, "now"));
  assert.throws(() => report("test", "", [], "now"));
  const selected = items.slice(0, 4);
  assert.deepEqual(
    experiments(selected).map((x) => x.refs),
    [[1, 3, 4], [2]],
  );
  const doc = report("x".repeat(90), "", selected, "now");
  assert.ok((doc.title + " · " + doc.body).slice(0, 900).includes("[S4]"));
  selected.forEach((x, i) =>
    assert.ok(doc.source.includes("[S" + (i + 1) + "] " + x.url)),
  );
  assert.ok(!doc.body.includes("https://"));
});
