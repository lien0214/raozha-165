import { webConfig } from "@/lib/config.server";

export const metadata = { title: "饒炸165" };
export const dynamic = "force-dynamic"; // 設定在啟動時讀，不要在 build 時寫死

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const cfg = JSON.stringify(webConfig()).replace(/</g, "\\u003c");
  return (
    <html lang="zh-Hant-TW">
      <head>
        <script dangerouslySetInnerHTML={{ __html: `window.__RAOZHA__=${cfg}` }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
