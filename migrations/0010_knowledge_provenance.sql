-- Preserve crawl provenance and chunk boundaries for newly indexed knowledge.
-- Existing rows are backfilled from their original ingestion timestamp.
ALTER TABLE knowledge_units ADD COLUMN fetched_at TEXT NOT NULL DEFAULT '';
ALTER TABLE knowledge_units ADD COLUMN updated_at TEXT NOT NULL DEFAULT '';
ALTER TABLE knowledge_units ADD COLUMN source_id TEXT NOT NULL DEFAULT '';
ALTER TABLE knowledge_units ADD COLUMN chunk_index INTEGER NOT NULL DEFAULT 0;
ALTER TABLE knowledge_units ADD COLUMN chunk_count INTEGER NOT NULL DEFAULT 1 CHECK(chunk_count >= 1 AND chunk_count <= 1000);

UPDATE knowledge_units
SET fetched_at = strftime('%Y-%m-%dT%H:%M:%fZ', created_at)
WHERE fetched_at = '';

UPDATE knowledge_units
SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', created_at)
WHERE updated_at = '';

CREATE INDEX IF NOT EXISTS idx_knowledge_units_source_id ON knowledge_units(source_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_units_fetched ON knowledge_units(fetched_at DESC);

INSERT OR IGNORE INTO titan_semantic_migrations(name)
VALUES('0010_knowledge_provenance.sql');
