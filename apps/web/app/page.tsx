// 用 <a>（整頁載入）而不是 <Link>：行員端與客戶螢幕各有自己的全域樣式，避免互相影響
const COUNTERS = ["01", "02", "03", "04", "05", "06", "07", "08"];

export default function Home() {
  return (
    <main style={{ fontFamily: "system-ui, sans-serif", padding: 32, lineHeight: 1.8 }}>
      <h1>饒炸165</h1>
      <ul>
        <li>
          <a href="/teller">行員端</a>（櫃台 03）
        </li>
        <li>
          <a href="/customer">客戶螢幕</a>（櫃台 03）
        </li>
        <li>
          <a href="/admin">主管</a>（全部櫃台）
        </li>
        <li>
          <a href="/family">家人手機（模擬）</a>：收「通知指定聯絡人」的訊息
        </li>
        <li>
          <a href="/desk165">165 專員席位（模擬）</a>：電話關懷時，行員可以邀請加入三方通話
        </li>
      </ul>
      <h2 style={{ fontSize: 16, marginTop: 24 }}>其他櫃台</h2>
      <table>
        <tbody>
          {COUNTERS.map((c) => (
            <tr key={c}>
              <td style={{ paddingRight: 16 }}>櫃台 {c}</td>
              <td style={{ paddingRight: 16 }}>
                <a href={`/teller?counter=${c}`}>行員</a>
              </td>
              <td>
                <a href={`/customer?counter=${c}`}>客戶</a>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}
