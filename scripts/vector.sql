-- Run after Alembic, on a PostgreSQL 17 server with pgvector installed.
BEGIN;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA IF NOT EXISTS pb_search;
CREATE TABLE IF NOT EXISTS pb_search.embedding (
    project_id varchar(36) REFERENCES public.projects(id) ON DELETE CASCADE,
    actor_id varchar(36) NOT NULL,
    revision integer NOT NULL,
    digest varchar(64) NOT NULL,
    embedding vector(768) NOT NULL,
    PRIMARY KEY(project_id,actor_id,revision,digest)
);
CREATE OR REPLACE FUNCTION pb_search.expire() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM pb_search.embedding WHERE project_id = NEW.id;
    RETURN NEW;
END
$$;
CREATE OR REPLACE TRIGGER expire_brief AFTER UPDATE OF version ON public.projects
FOR EACH ROW WHEN (OLD.version IS DISTINCT FROM NEW.version)
EXECUTE FUNCTION pb_search.expire();
COMMIT;
