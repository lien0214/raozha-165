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

畫面：`src/screens/`（Login → Home → Transfer → Result）；API：`src/api.ts`（對應 `apps/api/src/raozha_api/mobile.py`）。
