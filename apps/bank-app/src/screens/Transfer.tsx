// 轉帳：選收款人（或輸入帳號）→ 金額 → 確認 → 送出。
import { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { api, friendly, type Home, money, type Payee, type Transfer as TransferT } from "../api";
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
      onDone(await api.transfer(cid, payee.id, n, memo));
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
                onChangeText={setAcct}
                keyboardType="number-pad"
                placeholder="收款帳號"
                style={st.input}
                accessibilityLabel="收款帳號"
              />
              <Button title="下一步" kind="ghost" onPress={lookup} disabled={acct.replace(/\D/g, "").length < 8} busy={busy} />
            </Card>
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
              onChangeText={setAmount}
              keyboardType="number-pad"
              placeholder="0"
              style={[st.input, st.amount]}
              accessibilityLabel="金額"
            />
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

const st = StyleSheet.create({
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
  chipText: { fontSize: 17, color: C.brand, fontWeight: "600" },
  note: { fontSize: 17, color: C.mute, backgroundColor: C.bg, padding: 12, borderRadius: 10 },
});
