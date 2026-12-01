// 轉帳：選收款人（或輸入帳號）→ 金額 → 確認 → 送出。
import { useEffect, useRef, useState } from "react";
import { AppState, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { isOnCall } from "../../modules/call-state";
import { api, type DemoGroup, friendly, type Home, money, wan, type Payee, type Transfer as TransferT } from "../api";
import { Button, C, Card, Header, T } from "../ui";

const QUICK = [1000, 5000, 10000, 50000];

export function Transfer({
  home,
  onBack,
  onDone,
}: {
  home: Home;
  onBack: () => void;
  onDone: (t: TransferT) => void;
}) {
  const cid = home.customer.id;
  const [step, setStep] = useState<"payee" | "amount" | "confirm">("payee");
  const [payee, setPayee] = useState<Payee | null>(null);
  const [acct, setAcct] = useState("");
  const [amount, setAmount] = useState("");
  const [memo, setMemo] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState<DemoGroup[]>([]);
  useEffect(() => {
    api.demoAccounts().then(setDemo, () => setDemo([]));
  }, []);
  // 操作訊號（C-12）：只留彙總值
  const sig = useRef({ pasted: false, confirmAt: 0, switches: 0, amountEdits: 0 });
  useEffect(() => {
    const sub = AppState.addEventListener("change", (s) => {
      if (s === "background") sig.current.switches += 1; // 轉帳途中切到別的 App（例如去通訊軟體複製帳號）
    });
    return () => sub.remove();
  }, []);
  useEffect(() => {
    if (step === "confirm") sig.current.confirmAt = Date.now();
  }, [step]);
  const onAcct = (next: string) => {
    if (next.length - acct.length >= 6) sig.current.pasted = true; // 一次多了很多字＝貼上
    setAcct(next);
  };
  const onAmount = (next: string) => {
    if (next.length < amount.length) sig.current.amountEdits += 1; // 刪改金額
    setAmount(next);
  };
  const n = Number(amount.replace(/[^\d]/g, "")) || 0;
  const balance = home.account?.balance ?? 0;

  const lookup = async () => {
    setErr("");
    setBusy(true);
    try {
      const p = await api.lookup(cid, acct);
      setPayee(p);
      setStep("amount");
    } catch (e) {
      setErr(friendly(e));
    } finally {
      setBusy(false);
    }
  };

  const submit = async () => {
    if (!payee) return;
    setErr("");
    setBusy(true);
    try {
      const s = sig.current;
      onDone(
        await api.transfer(cid, payee.id, n, memo, {
          on_call: isOnCall(),
          pasted_account: s.pasted,
          confirm_ms: s.confirmAt ? Date.now() - s.confirmAt : 0,
          app_switches: s.switches,
          amount_edits: s.amountEdits,
        }),
      );
    } catch (e) {
      setErr(friendly(e));
    } finally {
      setBusy(false);
    }
  };

  const back = () => (step === "payee" ? onBack() : setStep(step === "confirm" ? "amount" : "payee"));

  return (
    <View style={{ flex: 1 }}>
      <Header title="轉帳" onBack={back} />
      <ScrollView contentContainerStyle={{ gap: 14, paddingBottom: 30 }} keyboardShouldPersistTaps="handled">
        {step === "payee" && (
          <>
            <Card style={{ gap: 10 }}>
              <Text style={T.h2}>轉給誰？</Text>
              {home.payees.length === 0 && <Text style={T.mute}>還沒有常用的收款人</Text>}
              {home.payees.map((p) => (
                <Pressable
                  key={p.id}
                  accessibilityRole="button"
                  onPress={() => {
                    setPayee(p);
                    setStep("amount");
                  }}
                  style={({ pressed }) => [st.row, pressed && { backgroundColor: C.brandSoft }]}
                >
                  <View style={{ flex: 1 }}>
                    <Text style={T.body}>
                      {p.name}
                      {p.relation ? `（${p.relation}）` : ""}
                    </Text>
                    <Text style={T.mute}>{p.account}</Text>
                  </View>
                  <Text style={{ fontSize: 26, color: C.mute }}>›</Text>
                </Pressable>
              ))}
            </Card>
            <Card style={{ gap: 10 }}>
              <Text style={T.h2}>輸入帳號</Text>
              <TextInput
                value={acct}
                onChangeText={onAcct}
                keyboardType="number-pad"
                placeholder="收款帳號"
                style={st.input}
                accessibilityLabel="收款帳號"
              />
              <Button title="下一步" kind="ghost" onPress={lookup} disabled={acct.replace(/\D/g, "").length < 8} busy={busy} />
            </Card>
            {demo.length > 0 && (
              <Card style={{ gap: 12 }}>
                <View>
                  <Text style={T.h2}>示範用帳號</Text>
                  <Text style={T.mute}>只有模擬資料；點一下帶入上面的帳號欄</Text>
                </View>
                {demo.map((g) => (
                  <View key={g.key} style={{ gap: 6 }}>
                    <Text style={[st.groupLabel, { color: TONE[g.key] }]}>
                      {g.label}・<Text style={st.groupHint}>{g.hint}</Text>
                    </Text>
                    <View style={st.chips}>
                      {g.accounts.map((a) => (
                        <Pressable
                          key={a.account}
                          accessibilityRole="button"
                          accessibilityLabel={`帶入${g.label} ${a.name}`}
                          onPress={() => {
                            setAcct(a.account);
                            setErr("");
                          }}
                          style={({ pressed }) => [
                            st.demo,
                            acct === a.account && { borderColor: C.brand, backgroundColor: C.brandSoft },
                            pressed && { opacity: 0.7 },
                          ]}
                        >
                          <Text style={st.demoName}>{a.name}</Text>
                          <Text style={st.demoAcct}>{a.account}</Text>
                        </Pressable>
                      ))}
                    </View>
                  </View>
                ))}
              </Card>
            )}
          </>
        )}

        {step === "amount" && payee && (
          <Card style={{ gap: 12 }}>
            <Text style={T.mute}>轉給</Text>
            <Text style={T.h2}>
              {payee.name}
              {payee.relation ? `（${payee.relation}）` : ""}
            </Text>
            <Text style={T.mute}>{payee.account}</Text>
            <Text style={[T.mute, { marginTop: 8 }]}>金額</Text>
            <TextInput
              value={n ? n.toLocaleString("en-US") : ""}
              onChangeText={onAmount}
              keyboardType="number-pad"
              placeholder="0"
              style={[st.input, st.amount]}
              accessibilityLabel="金額"
            />
            {n > 0 && <Text style={st.wan}>＝ {wan(n)}</Text>}
            <View style={st.chips}>
              {QUICK.map((q) => (
                <Pressable key={q} onPress={() => setAmount(String(n + q))} style={st.chip} accessibilityRole="button">
                  <Text style={st.chipText}>+{q.toLocaleString("en-US")}</Text>
                </Pressable>
              ))}
            </View>
            <Text style={T.mute}>可用餘額 {money(balance)}</Text>
            <TextInput value={memo} onChangeText={setMemo} placeholder="備註（可不填）" maxLength={40} style={st.input} />
            <Button title="下一步" onPress={() => setStep("confirm")} disabled={n <= 0 || n > balance} />
            {n > balance && <Text style={{ color: C.bad, fontSize: 17 }}>超過可用餘額</Text>}
          </Card>
        )}

        {step === "confirm" && payee && (
          <Card style={{ gap: 12 }}>
            <Text style={T.h2}>請確認</Text>
            <Line k="收款人" v={`${payee.name}${payee.relation ? `（${payee.relation}）` : ""}`} />
            <Line k="帳號" v={payee.account} />
            <Line k="金額" v={money(n)} strong />
            <Text style={[st.wan, { marginTop: -8 }]}>＝ {wan(n)}</Text>
            {memo ? <Line k="備註" v={memo} /> : null}
            {payee.times === 0 && <Text style={st.note}>這是您第一次轉帳給這個帳戶。</Text>}
            <Button title="確認轉帳" onPress={submit} busy={busy} />
          </Card>
        )}
        {err ? <Text style={{ color: C.bad, fontSize: 17 }}>{err}</Text> : null}
      </ScrollView>
    </View>
  );
}

function Line({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return (
    <View style={{ flexDirection: "row", justifyContent: "space-between", gap: 12 }}>
      <Text style={T.mute}>{k}</Text>
      <Text style={[T.body, strong && { fontSize: 24, fontWeight: "700" }]}>{v}</Text>
    </View>
  );
}

const TONE: Record<DemoGroup["key"], string> = {
  alert: C.warn,
  suspicious: C.warnMid,
  normal: C.ink,
  business: C.mute,
};

const st = StyleSheet.create({
  wan: { fontSize: 20, fontWeight: "700", color: C.brand, textAlign: "right" },
  row: {
    flexDirection: "row",
    alignItems: "center",
    paddingVertical: 12,
    paddingHorizontal: 4,
    borderBottomWidth: 1,
    borderBottomColor: C.line,
  },
  input: {
    fontSize: 18,
    borderWidth: 1,
    borderColor: C.line,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 12,
    color: C.ink,
    backgroundColor: "#fff",
  },
  amount: { fontSize: 32, fontWeight: "700", textAlign: "right" },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: { backgroundColor: C.brandSoft, borderRadius: 999, paddingHorizontal: 14, paddingVertical: 10 },
  chipText: { fontSize: 17, color: C.brandDark, fontWeight: "600" },
  groupLabel: { fontSize: 17, fontWeight: "700" },
  groupHint: { fontSize: 15, fontWeight: "400", color: C.mute },
  demo: {
    borderWidth: 1,
    borderColor: C.line,
    borderRadius: 12,
    paddingHorizontal: 12,
    paddingVertical: 8,
    backgroundColor: "#fff",
  },
  demoName: { fontSize: 16, color: C.ink, fontWeight: "600" },
  demoAcct: { fontSize: 14, color: C.mute, fontVariant: ["tabular-nums"] },
  note: { fontSize: 17, color: C.mute, backgroundColor: C.bg, padding: 12, borderRadius: 10 },
});
