import Link from "next/link";

export default function Home() {
  return (
    <main>
      <h1>饒炸165</h1>
      <ul>
        <li><Link href="/teller">行員端</Link></li>
        <li><Link href="/customer">客戶螢幕</Link></li>
        <li><Link href="/admin">主管</Link></li>
      </ul>
    </main>
  );
}
