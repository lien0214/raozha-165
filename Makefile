# 饒炸165 常用指令（在 repo 根目錄執行）
COMPOSE = docker compose -f infra/compose.yml
DB_URL  = postgresql://raozha:raozha-dev@localhost:5432/raozha

.PHONY: up up-gpu down reset seed test test-api test-asr test-web dev-api dev-web

up:            ## 起 db + migrate + api + web
	$(COMPOSE) up -d --build
up-gpu:        ## 連 asr 一起起（需要 NVIDIA GPU）
	$(COMPOSE) --profile gpu up -d --build
down:
	$(COMPOSE) down
reset:         ## 清掉資料庫重來
	$(COMPOSE) down -v

seed:          ## 產生模擬資料並灌進本機資料庫
	python3 db/seed/generate.py
	psql $(DB_URL) -v ON_ERROR_STOP=1 -q -f db/seed/out/seed.sql

test: test-api test-asr test-web
test-api:
	cd apps/api && uv run pytest -q
test-asr:
	cd apps/asr && uv run pytest -q
test-web:
	cd apps/web && npm run -s typecheck && npm run -s build

dev-api:
	cd apps/api && uv run uvicorn raozha_api.main:app --reload --port 8000
dev-web:
	cd apps/web && npm run dev
