export type Channel = "GitHub" | "Hacker News" | "DEV";
export type Finding = {
  channel: Channel;
  title: string;
  url: string;
  excerpt: string;
  date: string;
  metric: string;
};

export function endpoints(topic: string, tag: string): [Channel, string][] {
  const query = topic.trim();
  if (
    query.length < 3 ||
    query.length > 90 ||
    /[@:=/\\]|\b(?:sk_|ghp_|github_pat_|bearer\b)/i.test(query)
  )
    throw Error(
      "Use 3–90 public keywords. Leave out URLs, credentials and email addresses.",
    );
  const q = encodeURIComponent(query);
  const list: [Channel, string][] = [
    [
      "GitHub",
      "https://api.github.com/search/repositories?per_page=8&q=" +
        q +
        "+archived%3Afalse",
    ],
    [
      "Hacker News",
      "https://hn.algolia.com/api/v1/search?tags=comment&hitsPerPage=8&query=" +
        q,
    ],
  ];
  if (tag.trim()) {
    if (!/^[a-z0-9]{1,32}$/i.test(tag.trim()))
      throw Error("Use one DEV tag with only letters and numbers.");
    list.push([
      "DEV",
      "https://dev.to/api/articles?per_page=8&tag=" + tag.trim().toLowerCase(),
    ]);
  }
  return list;
}

function clean(value: unknown, max: number) {
  if (typeof value !== "string") return "";
  const text = value
    .slice(0, 5000)
    .replace(/<[^>]*>/g, " ")
    .replace(/&quot;/g, '"')
    .replace(/&#x27;|&#39;/g, "'")
    .replace(/&amp;/g, "&")
    .replace(/[\u202a-\u202e\u2066-\u2069]/g, "")
    .replace(/\s+/g, " ")
    .trim();
  return text.length > max
    ? Array.from(text)
        .slice(0, max - 1)
        .join("") + "…"
    : text;
}

export function findings(channel: Channel, data: unknown): Finding[] {
  const github = channel === "GitHub";
  const hn = channel === "Hacker News";
  const body = data as { items?: unknown; hits?: unknown };
  const rows = github ? body?.items : hn ? body?.hits : data;
  if (!Array.isArray(rows)) throw Error("Unexpected search response");
  const found = new Map<string, Finding>();
  for (const row of rows.slice(0, 8)) {
    if (!row || typeof row !== "object") continue;
    const title = clean(
      github ? row.full_name : hn ? row.story_title : row.title,
      110,
    );
    const excerpt = clean(hn ? row.comment_text : row.description, 320);
    if (!title || (hn && (!excerpt || !/^\d+$/.test(row.objectID)))) continue;
    const url = github
      ? row.html_url
      : hn
        ? "https://news.ycombinator.com/item?id=" + row.objectID
        : row.url;
    const host = github ? "github.com" : hn ? "news.ycombinator.com" : "dev.to";
    if (
      typeof url !== "string" ||
      !url.startsWith("https://" + host + "/") ||
      url.length > 500 ||
      /[\s\\]/.test(url)
    )
      continue;
    const date = clean(
      github ? row.pushed_at : hn ? row.created_at : row.published_at,
      40,
    ).slice(0, 10);
    const value = github ? row.stargazers_count : row.public_reactions_count;
    const metric =
      !hn && Number.isSafeInteger(value)
        ? value + (github ? " stars" : " reactions")
        : "";
    found.set(url, {
      channel,
      title,
      url,
      excerpt,
      metric,
      date: /^\d{4}-\d\d-\d\d$/.test(date) ? date : "",
    });
  }
  return [...found.values()];
}

export async function discover(
  topic: string,
  tag: string,
  signal: AbortSignal,
) {
  return Promise.all(
    endpoints(topic, tag).map(async ([channel, url]) => {
      try {
        const response = await fetch(url, {
          signal: AbortSignal.any([signal, AbortSignal.timeout(12000)]),
          credentials: "omit",
          referrerPolicy: "no-referrer",
          redirect: "error",
          cache: "no-store",
        });
        if (!response.ok) throw Error(String(response.status));
        return {
          channel,
          items: findings(channel, await response.json()),
          error: "",
        };
      } catch (err) {
        const limited =
          err instanceof Error && ["403", "429"].includes(err.message);
        return {
          channel,
          items: [] as Finding[],
          error: limited
            ? "Access limited. Retry later."
            : "Unavailable. Retry or change your search.",
        };
      }
    }),
  );
}

const themes: [RegExp, string, string][] = [
  [
    /\b(price|pricing|costs?|expensive|afford\w*|paywall|subscription)\b/i,
    "Cost",
    "Compare the cost of completing one core task against the alternatives. Ask prospective users what they pay today.",
  ],
  [
    /\b(privacy|private|secure|security|self[- ]host\w*|offline|consent)\b/i,
    "Privacy",
    "Prototype a workflow with minimal data sharing. Check whether users can tell what leaves their device.",
  ],
  [
    /\b(integration\w*|integrate\w*|sync\w*|api|webhook\w*|import\w*|export\w*)\b/i,
    "Integration",
    "Identify the tool users already rely on. Test one import or sync with real records and check for missing or duplicate entries.",
  ],
  [
    /\b(confusing|complicated|difficult|onboarding|setup|learning curve|friction)\b/i,
    "Ease of use",
    "Observe first-time users completing the core workflow. Record where they need help and test a shorter path.",
  ],
  [
    /\b(slow|latency|performance|unreliable|crash\w*|timeout\w*)\b/i,
    "Reliability",
    "Benchmark the same workflow across alternatives under identical conditions. Record failures and time to completion.",
  ],
];
export function experiments(items: Finding[]) {
  return themes
    .map(([pattern, title, action]) => ({
      title,
      action,
      refs: items.flatMap((item, i) =>
        pattern.test(item.title + " " + item.excerpt) ? [i + 1] : [],
      ),
    }))
    .filter((x) => x.refs.length)
    .sort((a, b) => b.refs.length - a.refs.length)
    .slice(0, 3);
}

export const prefix = "Market research · ";
export function report(
  topic: string,
  tag: string,
  items: Finding[],
  at: string,
) {
  if (!items.length || items.length > 4)
    throw Error("Select one to four sources.");
  const cite = (i: number) => "[S" + i + "]";
  // The owner-reviewed answer service previews the first 900 characters.
  const evidence = items.map((x, i) =>
    [cite(i + 1), x.channel, clean(x.title, 40), clean(x.excerpt, 92)]
      .filter(Boolean)
      .join(" · "),
  );
  const actions = experiments(items).map(
    (x) => x.refs.map(cite).join(" ") + " " + x.action,
  );
  return {
    title: prefix + topic.trim(),
    body: [
      "Public excerpts, unverified. Popularity does not establish demand.",
      ...evidence,
      "",
      "Source details",
      ...items.map((x, i) =>
        [cite(i + 1), x.date, x.title, x.excerpt].filter(Boolean).join(" · "),
      ),
      "",
      "Validation ideas",
      ...actions,
      "Interview target users about their current workaround before committing scope.",
    ].join("\n"),
    source: [
      "Retrieved " +
        at +
        " · " +
        topic.trim() +
        (tag.trim() ? " · DEV tag #" + tag.trim() : ""),
      ...items.map((x, i) => cite(i + 1) + " " + x.url + " " + x.metric),
    ].join("\n"),
  };
}
