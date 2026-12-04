-- 饒炸165 對話 RAG（v0.6）：過去的示範對話，以「一來一往」（行員問＋客戶答）為單位存向量。
-- 設計見 docs/50-architecture/rag.md；匯入：python -m raozha_agent.conv_rag ingest（apps/agent）。
--
-- 參考資料（知識庫），不是事件：可以整批重新匯入。內容是 LLM 依 165 公開案例寫的模擬對話（data/agent-eval），
-- 不是真實錄音；畫面上一律稱「類似對話」，只給行員看。

-- migrate:up
create table conv_turns (
  id          text primary key,              -- <dialogue_id>#<turn_id>
  dialogue_id text not null,
  family      text not null,                 -- 同一個案例／劇本的不同說法（plain／asr／taigi）；顯示時同一家只取一筆
  source      text not null,                 -- dataset.v2／dialogues
  split       text not null default '',      -- dev／test（評測用）
  scam_group  text not null default '',      -- 假冒檢警、假交友、正常…
  title       text not null default '',
  turn_no     int not null,
  teller_q    text not null default '',      -- 行員前一句
  customer    text not null,                 -- 客戶這句
  codes       text[] not null default '{}',  -- 這句的話術特徵（標註）
  next_q      text not null default '',      -- 行員接著怎麼問
  next_did    text[] not null default '{}',
  outcome     text not null default '',      -- 整段對話的結果：withdraw／hold／insist
  embedding   vector(1024) not null,         -- BAAI/bge-m3（teller_q＋customer），已 L2 正規化
  model       text not null
);
create index conv_turns_embedding_idx on conv_turns using hnsw (embedding vector_cosine_ops);
create index conv_turns_dialogue_idx on conv_turns (dialogue_id);

-- migrate:down
drop table if exists conv_turns;
