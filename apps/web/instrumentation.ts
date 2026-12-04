/* 伺服器啟動時就讀設定：檔案有錯馬上知道，不要等到第一個人開網頁。 */
export async function register() {
  if (process.env.NEXT_RUNTIME === "nodejs") (await import("./lib/config.server")).webConfig();
}
