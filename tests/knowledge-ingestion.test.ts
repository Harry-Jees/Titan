import { describe, expect, it } from "vitest";
import { indexKnowledgeChunk } from "../src/knowledge";

function createEnv(changes: number[] = [1]) {
  const statements: Array<{ sql: string; params: unknown[] }> = [];
  const DB = {
    prepare(sql: string) {
      const query: any = {
        params: [] as unknown[],
        bind(...params: unknown[]) {
          query.params = params;
          return query;
        },
        async run() {
          statements.push({ sql, params: query.params });
          return { meta: { changes: changes.shift() ?? 1 } };
        },
      };
      return query;
    },
  };
  return { env: { DB } as any, statements };
}

const baseInput = {
  sourceUrl: "https://docs.example.org/guide",
  title: "Guide",
  content: "A bounded knowledge chunk with source provenance.",
  kind: "web-crawl",
  sourceHash: "a".repeat(64),
  sourceId: "python-docs",
  fetchedAt: "2026-11-25T17:00:00.000Z",
  chunkIndex: 1,
  chunkCount: 3,
};

describe("knowledge ingestion provenance", () => {
  it("stores source identity, fetch time, hashes and chunk coordinates", async () => {
    const { env, statements } = createEnv([1]);
    const inserted = await indexKnowledgeChunk(env, baseInput);

    expect(inserted).toBe(true);
    expect(statements).toHaveLength(1);
    expect(statements[0].sql).toContain("source_hash");
    expect(statements[0].sql).toContain("fetched_at");
    expect(statements[0].sql).toContain("source_id");
    expect(statements[0].sql).toContain("chunk_index");
    expect(statements[0].params).toContain(baseInput.sourceHash);
    expect(statements[0].params).toContain(baseInput.sourceId);
    expect(statements[0].params).toContain(baseInput.fetchedAt);
    expect(statements[0].params).toContain(baseInput.chunkIndex);
    expect(statements[0].params).toContain(baseInput.chunkCount);
  });

  it("refreshes provenance for a duplicate without counting it as a new insert", async () => {
    const { env, statements } = createEnv([0, 1]);
    const inserted = await indexKnowledgeChunk(env, baseInput);

    expect(inserted).toBe(false);
    expect(statements).toHaveLength(2);
    expect(statements[1].sql).toContain("UPDATE knowledge_units");
    expect(statements[1].sql).toContain("updated_at=CURRENT_TIMESTAMP");
    expect(statements[1].params).toContain(baseInput.sourceHash);
    expect(statements[1].params).toContain(baseInput.sourceId);
  });

  it("rejects inconsistent chunk coordinates before writing", async () => {
    const { env, statements } = createEnv();
    const inserted = await indexKnowledgeChunk(env, { ...baseInput, chunkIndex: 3, chunkCount: 3 });

    expect(inserted).toBe(false);
    expect(statements).toHaveLength(0);
  });
});
