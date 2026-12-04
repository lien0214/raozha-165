# 饒炸165 常用指令（在 repo 根目錄執行）
CFG = python3 scripts/config.py
COMPOSE = env $$($(CFG) env) docker compose -f infra/compose.yml   # port 與連結讀 config.yaml

.PHONY: up up-lan up-gpu down reset seed psql test test-seed test-db test-common test-agent test-api test-asr test-web test-bank-app e2e lint safety contracts ci dev-api dev-web tunnel

up:            ## 起 db + migrate + api + web
	$(COMPOSE) up -d --build
up-lan:        ## demo 用：api 開放給同一個區網的手機（手機銀行 app）；只放模擬資料
	$(COMPOSE) -f infra/compose.lan.yml up -d --build
	@echo "手機 app 的 API 位址：http://$$(ipconfig getifaddr en0):$$($(CFG) get ports.api 8000)"
up-gpu:        ## 連 asr 一起起（需要 NVIDIA GPU）
	$(COMPOSE) --profile gpu up -d --build
down:
	$(COMPOSE) down
reset:         ## 清掉資料庫重來
	$(COMPOSE) down -v

seed:          ## 產生模擬資料並灌進本機資料庫
	python3 db/seed/generate.py
	$(COMPOSE) exec -T db psql -U raozha -d raozha -v ON_ERROR_STOP=1 -q < db/seed/out/seed.sql

psql:          ## 進資料庫（用 db 容器裡的 psql）
	$(COMPOSE) exec db psql -U raozha -d raozha

test: test-seed test-db test-common test-agent test-api test-asr test-web test-bank-app   ## 單元＋整合測試（test-db 需要 make up）
test-seed:     ## 模擬資料產生器（不需要資料庫）
	uv run -q --no-project --with pytest pytest -q db/seed/tests
test-db:       ## schema 整合測試（開臨時資料庫，跑完刪掉）
	uv run -q --no-project --with pytest --with "psycopg[binary]" pytest -q db/tests
test-common:
	cd apps/common && uv run pytest -q
test-agent:
	cd apps/agent && uv run pytest -q
test-api:
	cd apps/api && uv run pytest -q
test-asr:
	cd apps/asr && uv run pytest -q
test-web:
	cd apps/web && npm run -s typecheck && npm test && npm run -s build

test-bank-app: ## 手機銀行 app（模擬）：型別檢查
	cd apps/bank-app && npx tsc --noEmit

e2e:           ## 起整套、灌資料、跑 Playwright
	$(MAKE) up seed
	cd e2e && npm ci --silent && npx playwright install chromium >/dev/null && env $$(python3 ../scripts/config.py env) npx playwright test

lint:
	for a in common agent; do (cd apps/$$a && uv run ruff check . && uv run ruff format --check .) || exit 1; done
	cd apps/api && uv run ruff check . && uv run ruff format --check .
	cd apps/asr && uv run ruff check . && uv run ruff format --check .
	uvx ruff check db/ && uvx ruff format --check db/
	cd apps/web && npm run -s typecheck
	bash scripts/export-openapi.sh --check

safety:        ## 資料防護、密鑰掃描、依賴漏洞
	bash scripts/ci/check-no-data.sh
	docker run --rm -v "$$PWD:/repo" zricethezav/gitleaks:latest git /repo --no-banner --redact
	for a in api asr; do (cd apps/$$a && uv export -q --frozen --no-dev --no-hashes --no-emit-project --no-emit-local > /tmp/req-$$a.txt && uvx -q pip-audit -r /tmp/req-$$a.txt); done
	cd apps/web && npm audit --audit-level=high --omit=dev
	cd e2e && npm audit --audit-level=high --omit=dev

contracts:     ## 從 api/asr 匯出 OpenAPI（Postman 與前端型別的來源）
	bash scripts/export-openapi.sh

ci: lint test safety e2e   ## 本機跑一次跟 CI 一樣的檢查

dev-api:
	cd apps/api && uv run uvicorn raozha_api.main:app --reload --port $$(python3 ../../scripts/config.py get ports.api 8000)
dev-web:
	cd apps/web && PORT=$$(python3 ../../scripts/config.py get ports.web 3000) npm run dev
tunnel:        ## GPU 機器的 asr、embed 轉到本機（斷線自動重連）
	bash scripts/tunnel.sh
