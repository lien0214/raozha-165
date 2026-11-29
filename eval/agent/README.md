# Agent 評測

比較三種理解模式（`rules`／`llm`／`hybrid`）在同一批對話上的表現，給 SOP 與 prompt 迭代用（見 `docs/50-architecture/agent-design.md`）。

| 檔案 | 用途 |
|---|---|
| `plans.py` | 對話劇本：**先定標準答案再寫對話**。15 種情境（9 詐騙、6 相似但正常），每一步標好話術特徵、用途、稱謂、決定 |
| `gen_dialogues.py` | 依劇本讓 LLM 寫出客戶的話（3 種風格：口語、台語腔、語音辨識錯字；2 個版本：dev／test）→ `data/agent-eval/dialogues.jsonl` |
| `gold.yaml` | **人工撰寫**的黃金集（9 段，刻意寫得比較難）；不拿來調參，只用來檢查「同一個模型出題又作答」的偏誤 |
| `run_eval.py` | 在程式內跑 harness（不需要資料庫），算 Agent 層與系統層指標；LLM 回覆有快取 |
| `reflect.py` | 讀評測錯誤，請 LLM 提出定義／例句修改建議 → 給人審核的報告（不改檔） |
| `ITERATIONS.md` | 每一輪改了什麼、數字怎麼變 |

```bash
ssh -N -L 8200:127.0.0.1:8200 ryan5080          # 開發用 LLM（vLLM，Qwen3-8B AWQ）
cd apps/agent && uv run python ../../eval/agent/gen_dialogues.py --out ../../data/agent-eval/dialogues.jsonl
cd apps/api && uv run --with pyyaml python ../../eval/agent/run_eval.py --data ../../data/agent-eval/dialogues.jsonl --split dev
cd apps/api && uv run --with pyyaml python ../../eval/agent/run_eval.py --data ../../data/agent-eval/dialogues.jsonl --split test --errors 0
cd apps/api && uv run --with pyyaml python ../../eval/agent/run_eval.py --gold ../../eval/agent/gold.yaml --split gold
```

規則：只看 dev 的錯誤來改 prompt／定義；test 只看總數字；gold 不調參。例句不可直接抄 dev 的句子。
