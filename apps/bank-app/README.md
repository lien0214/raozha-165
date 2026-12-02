# 示範銀行（手機銀行 app，模擬）

饒炸165 的電話通路 demo：在 app 轉帳 → 被暫停規則攔下 → 行員打電話關懷 → app 顯示結果。
只有模擬資料；「示範銀行」是虛構的銀行。設計見 `docs/50-architecture/bank-app.md`。

```bash
# 在 repo 根目錄
make up-lan            # api 開放給區網，會印出 API 位址

# 這個資料夾
npm install
EXPO_PUBLIC_API_URL=http://<電腦的區網 IP>:8000 npx expo start   # iPhone 裝 Expo Go 掃 QR code
npx expo start --web   # 用瀏覽器預覽（api 的 CORS 已允許 localhost:8081）
npx tsc --noEmit       # 型別檢查
```

## 網頁版（不用 iOS build）

功能跟 App 一樣，包含 App 內通話（`src/audio.web.ts` 用 Web Audio 收音、播放，16 kHz PCM16，跟行員網頁同一套做法）。

```bash
make up                                                        # repo 根目錄
EXPO_PUBLIC_API_URL=http://localhost:8000 npx expo start --web  # 這個資料夾 → http://localhost:8081
```

- **麥克風只在 https 或 localhost 能用**：在跑 api 的那台電腦用瀏覽器開就可以通話。手機要用的話，網頁和 api 都要有 https（例如反向代理＋憑證），否則只能看畫面、不能通話。
- 網頁版偵測不到「轉帳時正在講電話」（C-12 的 iOS CallKit 訊號），其他暫停規則不受影響。
- 已驗證（12/02，Chromium 假麥克風）：轉帳被暫停 → 行員撥打 → 網頁接聽 → 雙向音訊都有送出、播放。

畫面：`src/screens/`（Login → Home → Transfer → Result）；API：`src/api.ts`（對應 `apps/api/src/raozha_api/mobile.py`）。
