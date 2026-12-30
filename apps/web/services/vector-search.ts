import { createHash } from "node:crypto";

type Embed = (input: string[]) => Promise<number[][]>;
type Store = (batch: {
  documents: string[];
  query: number[];
  additions: Record<string, number[]>;
}) => Promise<Record<string, number>>;

export async function persistentSearch(
  input: string[],
  embed: Embed,
  store: Store,
  model = "nomic-embed-text",
) {
  const [question, ...records] = input;
  const documents = records.map((text) =>
    createHash("sha256")
      .update(model + ":v1:" + text)
      .digest("hex"),
  );
  const [query] = await embed([question]);
  const chunkLimit = 64;
  const scores: Record<string, number> = {};
  for (let start = 0; start < documents.length; start += chunkLimit) {
    const docChunk = documents.slice(start, start + chunkLimit);
    const recChunk = records.slice(start, start + chunkLimit);
    const batch = { documents: docChunk, query };
    let chunkScores = await store({ ...batch, additions: {} });
    const missing = docChunk.flatMap((digest, i) =>
      Object.hasOwn(chunkScores, digest) ? [] : [i],
    );
    if (missing.length) {
      const vectors = await embed(missing.map((i) => recChunk[i]));
      if (vectors.length !== missing.length)
        throw Error("Incomplete document batch");
      const additions = Object.fromEntries(
        missing.map((i, j) => [docChunk[i], vectors[j]]),
      );
      chunkScores = await store({ ...batch, additions });
    }
    Object.assign(scores, chunkScores);
  }
  const similarities = documents.map((digest) => scores[digest]);
  if (similarities.some((n) => !Number.isFinite(n) || Math.abs(n) > 1.001))
    throw Error("Invalid similarity");
  return { similarities };
}
