
// 用 <a>（整頁載入）而不是 <Link>：行員端與客戶螢幕各有自己的全域樣式，避免互相影響
export default function Home() {
  return (
    <main>
      <h1>饒炸165</h1>
      <ul>
        <li><a href="/teller">行員端</a></li>
        <li><a href="/customer">客戶螢幕</a></li>
        <li><a href="/admin">主管</a></li>
      </ul>
    </main>
  );
}
