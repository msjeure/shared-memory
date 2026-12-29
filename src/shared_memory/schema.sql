-- Every version of a memory is its own row. Versions of the same memory share
-- lineage_id, and exactly one of them is active.
CREATE TABLE IF NOT EXISTS memories (
    id          text PRIMARY KEY,
    lineage_id  text NOT NULL,
    supersedes  text REFERENCES memories (id) ON DELETE SET NULL,
    content     text NOT NULL CHECK (length(content) BETWEEN 1 AND 2000),
    category    text NOT NULL CHECK (category IN ('profile', 'preference', 'project', 'person', 'fact')),
    topic       text NOT NULL DEFAULT '',
    source      text NOT NULL,
    active      boolean NOT NULL DEFAULT true,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS memories_one_active_per_lineage
    ON memories (lineage_id) WHERE active;
