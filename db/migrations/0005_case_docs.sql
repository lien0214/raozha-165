-- 饒炸165 相似案例的 RAG 資料庫（v0.5）：案例與新聞、分段、向量。
-- 設計見 docs/50-architecture/rag.md；匯入：python -m raozha_agent.rag ingest（apps/agent）。
--
-- 這是參考資料（知識庫），不是事件：可以重新匯入、整批替換。
-- 授權：kind = official（165、金管會，照原文）／news（新聞，只給行員看摘要與出處）／fictional（虛構示範案例，可自由使用）。
-- 新聞有著作權：只匯入本機資料庫；雲端環境（AWS）只匯入 fictional。向量在本地算（apps/embed），不送雲端服務。

-- migrate:up
create extension if not exists vector;

create table case_docs (
  id                text primary key,
  kind              text not null check (kind in ('official', 'news', 'fictional')),
  source            text not null,
  url               text not null default '',
  title             text not null,
  published_at      text not null default '',
  summary           text not null default '',
  body              text not null,
  scam_types        text[] not null default '{}',
  patterns          text[] not null default '{}',
  counter_intercept boolean not null default false,
  elder             boolean not null default false,
  redistribute      boolean not null default false,
  image             text not null default '',
  ingested_at       timestamptz not null default now()
);

create table case_chunks (
  doc_id    text not null references case_docs(id) on delete cascade,
  n         int not null,
  text      text not null,
  embedding vector(1024) not null,   -- BAAI/bge-m3 dense，已 L2 正規化
  model     text not null,
  primary key (doc_id, n)
);
create index case_chunks_embedding_idx on case_chunks using hnsw (embedding vector_cosine_ops);

-- migrate:down
drop table if exists case_chunks;
drop table if exists case_docs;
