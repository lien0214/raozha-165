// 首頁：餘額、待銀行確認的轉帳、最近交易。
import { useCallback, useEffect, useState } from "react";
import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { api, friendly, type Home as HomeData, money, type Transfer } from "../api";
import { Button, C, Card, T } from "../ui";

const KIND: Record<string, string> = {
  transfer: "轉帳",
  withdrawal: "提款",
  deposit: "存款",
  salary: "薪資",
  pension: "年金",
  bill_payment: "繳費",
  interest: "利息",
  "time_deposit.paid_out": "定存解約入帳",
  "time_deposit.terminated": "定存解約",
};

const CHANNEL: Record<string, string> = {
  mobile: "手機銀行",
  netbank: "網路銀行",
  counter: "臨櫃",
  phone: "電話確認後",
  atm: "ATM",
  system: "自動",
};

export function Home({
  cid,
  onTransfer,
  onOpen,
  onLogout,
}: {
  cid: string;
  onTransfer: (h: HomeData) => void;
  onOpen: (t: Transfer) => void;
  onLogout: () => void;
}) {
  const [h, setH] = useState<HomeData | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      setH(await api.home(cid));
      setErr("");
    } catch (e) {
      setErr(friendly(e));
    } finally {
      setBusy(false);
    }
  }, [cid]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <ScrollView
      contentContainerStyle={{ gap: 14, paddingBottom: 30 }}
      refreshControl={<RefreshControl refreshing={busy} onRefresh={load} />}
    >
      <View style={st.top}>
        <View>
          <Text style={T.mute}>示範銀行</Text>
          <Text style={T.h1}>{h ? `${h.customer.name}，您好` : " "}</Text>
        </View>
        <Pressable accessibilityRole="button" onPress={onLogout} hitSlop={10}>
          <Text style={{ color: C.brand, fontSize: 17, fontWeight: "600" }}>登出</Text>
        </Pressable>
      </View>
      {err ? <Text style={{ color: C.bad, fontSize: 17 }}>{err}</Text> : null}

      <Card style={st.balance}>
        <Text style={[T.mute, { color: "#ffd6d9" }]}>活期存款 {h?.account?.no ?? ""}</Text>
        <Text style={[T.big, { color: "#fff" }]}>{h?.account ? money(h.account.balance) : "—"}</Text>
        <Text style={{ color: "#ffd6d9", fontSize: 15 }}>可用餘額</Text>
      </Card>

      <Button title="轉帳" onPress={() => h && onTransfer(h)} disabled={!h} />

      {h?.pending.map((t) => (
        <Pressable key={t.transfer_id} accessibilityRole="button" onPress={() => onOpen(t)}>
          <Card style={st.pending}>
            <Text style={[T.h2, { color: C.warn }]}>等銀行跟您確認</Text>
            <Text style={T.body}>
              轉給 {t.payee_name} {money(t.amount)}
            </Text>
            <Text style={T.mute}>行員會打電話給您。確認之前，錢不會轉出去。</Text>
          </Card>
        </Pressable>
      ))}

      <Card style={{ gap: 4 }}>
        <Text style={[T.h2, { marginBottom: 6 }]}>最近交易</Text>
        {h?.recent.length === 0 && <Text style={T.mute}>沒有交易</Text>}
        {h?.recent.map((m, i) => (
          <View key={`${m.at}-${i}`} style={st.row}>
            <View style={{ flex: 1 }}>
              <Text style={T.body}>
                {KIND[m.type] ?? m.type}
                {m.to_name ? `・${m.to_name}` : ""}
              </Text>
              <Text style={T.mute}>
                {m.at.slice(5, 10).replace("-", "/")}　{CHANNEL[m.channel] ?? ""}
              </Text>
            </View>
            <Text style={[T.body, { fontWeight: "700", color: m.direction === "in" ? C.ok : C.ink }]}>
              {m.direction === "in" ? "+" : "−"}
              {money(m.amount).replace("NT$ ", "")}
            </Text>
          </View>
        ))}
      </Card>
    </ScrollView>
  );
}

const st = StyleSheet.create({
  top: { flexDirection: "row", justifyContent: "space-between", alignItems: "flex-end", paddingTop: 10 },
  balance: { backgroundColor: C.brand, borderColor: C.brand, gap: 4, paddingVertical: 22 },
  pending: { backgroundColor: C.warnSoft, borderWidth: 1, borderColor: "#f2d49a", gap: 6 },
  row: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: C.line,
  },
});
