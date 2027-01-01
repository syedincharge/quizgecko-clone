CREATE TABLE IF NOT EXISTS workspaces (
    id                UUID PRIMARY KEY,
    name              TEXT NOT NULL,
    access_token_hash TEXT NOT NULL UNIQUE,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_accessed_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at        TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS sources (
    id           UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces (id),
    filename     TEXT NOT NULL,
    source_type  TEXT NOT NULL CONSTRAINT sources_source_type_check
        CHECK (source_type IN
            ('pdf', 'image', 'audio', 'video', 'text', 'docx', 'pptx', 'web')),
    storage_key  TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS artifacts (
    id            UUID PRIMARY KEY,
    workspace_id  UUID NOT NULL REFERENCES workspaces (id),
    artifact_type TEXT NOT NULL
        CHECK (artifact_type IN ('learning_blueprint', 'quiz', 'mind_map')),
    title         TEXT NOT NULL,
    content       JSONB NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id           UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces (id),
    role         TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content      TEXT NOT NULL,
    sources      JSONB NOT NULL DEFAULT '[]',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

-- Files kept as they are: no text is extracted from them and nothing is
-- indexed, so there is no source_type CHECK here. That is the whole point of
-- the table -- "sources" holds learning material the readers understood,
-- this holds whatever else the workspace needs to keep.
CREATE TABLE IF NOT EXISTS attachments (
    id           UUID PRIMARY KEY,
    workspace_id UUID NOT NULL REFERENCES workspaces (id),
    filename     TEXT NOT NULL,
    -- What the client said it was. Never trusted for anything but serving
    -- the file back, because it is the uploader's word.
    content_type TEXT NOT NULL,
    size_bytes   BIGINT NOT NULL CHECK (size_bytes > 0),
    storage_key  TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS sources_workspace ON sources (workspace_id);
CREATE UNIQUE INDEX IF NOT EXISTS artifacts_one_per_type
    ON artifacts (workspace_id, artifact_type);
CREATE INDEX IF NOT EXISTS chat_messages_workspace ON chat_messages (workspace_id);
CREATE INDEX IF NOT EXISTS attachments_workspace ON attachments (workspace_id);

-- The list above must match SourceType in multimodal/structured.py. 'video'
-- was missing, and CREATE TABLE IF NOT EXISTS leaves an existing table alone,
-- so a database created before this fix keeps the old constraint and rejects
-- every video. Replacing it by name is idempotent and costs nothing on a
-- table that is already right.
ALTER TABLE sources DROP CONSTRAINT IF EXISTS sources_source_type_check;
ALTER TABLE sources ADD CONSTRAINT sources_source_type_check
    CHECK (source_type IN
        ('pdf', 'image', 'audio', 'video', 'text', 'docx', 'pptx', 'web'));
