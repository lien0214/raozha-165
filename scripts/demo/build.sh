#!/usr/bin/env bash
# 建置雷神副駕的靜態展示版（GitHub Pages）：只帶 /copilot、/copilot/customer，播放 scripts/demo/steps.json。
# 用法：scripts/demo/build.sh <輸出資料夾> [basePath，預設 /thor-copilot]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=${1:?輸出資料夾}
BASE=${2:-/thor-copilot}
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
rsync -a --exclude node_modules --exclude .next "$ROOT/apps/web/" "$W/"
cd "$W"
rm -rf app/admin app/desk165 app/family app/teller app/customer instrumentation.ts lib/config.server.ts lib/config.test.ts
mkdir -p public/demo && cp "$ROOT/scripts/demo/steps.json" public/demo/steps.json
cat > next.config.mjs <<CFG
/** @type {import('next').NextConfig} */
export default { output: "export", basePath: "$BASE", trailingSlash: true, images: { unoptimized: true } };
CFG
cat > app/layout.tsx <<'TSX'
export const metadata = { title: "雷神副駕 Thor Copilot（展示版）" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-Hant-TW">
      <body>{children}</body>
    </html>
  );
}
TSX
cat > app/page.tsx <<TSX
const B = "$BASE";
export default function Home() {
  return (
    <main style={{ font: "17px/1.7 -apple-system,'PingFang TC','Noto Sans TC',sans-serif", maxWidth: 640, margin: "64px auto", padding: "0 20px", color: "#141a26" }}>
      <h1 style={{ fontSize: 34, margin: "0 0 4px" }}>雷神副駕 Thor Copilot</h1>
      <p style={{ color: "#5b6475", marginTop: 0 }}>銀行臨櫃防詐的行員輔助系統・靜態展示版</p>
      <p>
        這是一段<b>錄好的真實系統操作</b>：語音轉文字之後，由 LLM（Claude Haiku 5.5）理解客戶的話、RAG 比對相似案例，
        依防詐 SOP 建議行員下一句怎麼問。展示版不連伺服器，用「下一步」或鍵盤 → 播放。
      </p>
      <p>建議並排開兩個視窗，兩邊會同步：</p>
      <p style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        <a href={B + "/copilot/"} target="_blank" style={{ background: "#cc2b25", color: "#fff", padding: "12px 20px", borderRadius: 12, textDecoration: "none", fontWeight: 700 }}>行員端</a>
        <a href={B + "/copilot/customer/"} target="_blank" style={{ background: "#141a26", color: "#fff", padding: "12px 20px", borderRadius: 12, textDecoration: "none", fontWeight: 700 }}>客戶螢幕</a>
      </p>
      <p style={{ color: "#5b6475", fontSize: 14 }}>
        全部為模擬資料（客戶、帳戶、交易、雷神訊號），未串接任何銀行系統。AI 只給建議，不放行交易。第 59 組「饒詐165」。
      </p>
    </main>
  );
}
TSX
npm ci --silent >/dev/null 2>&1
NEXT_PUBLIC_DEMO=1 NEXT_PUBLIC_BASE_PATH="$BASE" npx next build > build.log 2>&1 || { tail -30 build.log; exit 1; }
rm -rf "$OUT" && mkdir -p "$OUT" && cp -R out/. "$OUT/"
echo "built → $OUT"
