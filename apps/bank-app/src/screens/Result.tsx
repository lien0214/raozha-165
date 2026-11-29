// 轉帳結果：已轉出，或「等銀行跟您確認」（每 3 秒更新一次，直到電話確認有結果）。
import { useEffect, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { api, money, type Transfer } from "../api";
import { Button, C, Card, T } from "../ui";

const LOOK: Record<string, { title: string; color: string; bg: string; mark: string }> = {
  posted: { title: "轉帳成功", color: C.ok, bg: C.okSoft, mark: "✓" },
  review: { title: "需要跟您確認一下", color: C.warn, bg: C.warnSoft, mark: "!" },
  cancelled: { title: "這筆轉帳已取消", color: C.brand, bg: C.brandSoft, mark: "✓" },
  held: { title: "這筆轉帳先暫停", color: C.brand, bg: C.brandSoft, mark: "Ⅱ" },
  pending: { title: "處理中", color: C.mute, bg: C.bg, mark: "…" },
};

export function Result({ cid, first, onHome }: { cid: string; first: Transfer; onHome: () => void }) {
  const [t, setT] = useState(first);
  useEffect(() => {
    if (t.status !== "review" && t.status !== "pending") return;
    const id = setInterval(async () => {
      try {
        setT(await api.status(cid, t.transfer_id));
      } catch {
        // 網路暫時不通：下一輪再試
      }
    }, 3000);
    return () => clearInterval(id);
  }, [cid, t.transfer_id, t.status]);

  const look = LOOK[t.status] ?? LOOK.pending;
  return (
    <View style={{ flex: 1, gap: 16, paddingTop: 30 }}>
      <View style={[st.mark, { backgroundColor: look.bg }]}>
        <Text style={[st.markText, { color: look.color }]}>{look.mark}</Text>
      </View>
      <Text style={[T.h1, { textAlign: "center", color: look.color }]}>{look.title}</Text>
      <Card style={{ gap: 8 }}>
        <Text style={T.body}>
          轉給 {t.payee_name}　<Text style={{ fontWeight: "700" }}>{money(t.amount)}</Text>
        </Text>
        <Text style={[T.body, { color: C.mute }]}>{t.message}</Text>
      </Card>
      {t.status === "review" && (
        <Card style={{ gap: 6, backgroundColor: C.bg }}>
          <Text style={T.body}>銀行的電話是 02-0000-0000。</Text>
          <Text style={T.mute}>有人自稱銀行、檢警，要您改用別的方式轉帳，請先掛掉，打 165 問問看。</Text>
        </Card>
      )}
      <View style={{ flex: 1 }} />
      <Button title="回首頁" kind={t.status === "review" ? "ghost" : "primary"} onPress={onHome} />
    </View>
  );
}

const st = StyleSheet.create({
  mark: { width: 96, height: 96, borderRadius: 48, alignSelf: "center", alignItems: "center", justifyContent: "center" },
  markText: { fontSize: 48, fontWeight: "800" },
});
