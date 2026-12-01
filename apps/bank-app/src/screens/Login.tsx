// 模擬登入：選一位模擬客戶（沒有真的帳密；demo 用）。
import { useEffect, useState } from "react";
import { FlatList, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { api, apiUrl, type Customer, friendly, setApiUrl } from "../api";
import { Button, C, Card, T } from "../ui";

export function Login({ onLogin }: { onLogin: (c: Customer) => void }) {
  const [url, setUrl] = useState(apiUrl());
  const [list, setList] = useState<Customer[] | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [q, setQ] = useState("");
  const [showUrl, setShowUrl] = useState(false);

  const load = async () => {
    setBusy(true);
    setErr("");
    setApiUrl(url);
    try {
      setList(await api.customers());
    } catch (e) {
      setErr(friendly(e));
      setList(null);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    load();
    // 只在第一次載入
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const shown = (list ?? []).filter((c) => !q || c.name.includes(q) || c.id === q.toUpperCase()).slice(0, 40);

  return (
    <View style={{ flex: 1, gap: 14 }}>
      <View style={st.brand}>
        <View style={st.logoRow}>
          <View style={st.mark}>
            <Text style={st.markText}>示</Text>
          </View>
          <Text style={st.logo}>示範銀行</Text>
        </View>
        <Text style={T.mute}>手機銀行（模擬）・只有模擬資料</Text>
      </View>
      {(showUrl || !list) && (
      <Card style={{ gap: 10 }}>
        <Text style={T.mute}>銀行系統位址</Text>
        <TextInput
          value={url}
          onChangeText={setUrl}
          autoCapitalize="none"
          autoCorrect={false}
          style={st.input}
          accessibilityLabel="銀行系統位址"
        />
        <Button title="連線" kind="ghost" onPress={load} busy={busy} />
        {err ? <Text style={{ color: C.bad, fontSize: 17 }}>{err}</Text> : null}
      </Card>
      )}
      {list && (
        <Card style={{ flex: 1, gap: 10, paddingBottom: 6 }}>
          <Text style={T.h2}>選擇要登入的客戶</Text>
          <TextInput value={q} onChangeText={setQ} placeholder="搜尋姓名" style={st.input} />
          <FlatList
            data={shown}
            keyExtractor={(c) => c.id}
            renderItem={({ item }) => (
              <Pressable
                accessibilityRole="button"
                onPress={() => onLogin(item)}
                style={({ pressed }) => [st.row, pressed && { backgroundColor: C.brandSoft }]}
              >
                <Text style={T.body}>{item.name}</Text>
                <Text style={T.mute}>{item.age ? `${item.age} 歲` : ""}</Text>
              </Pressable>
            )}
          />
        </Card>
      )}
      {list && !showUrl && (
        <Pressable accessibilityRole="button" onPress={() => setShowUrl(true)} hitSlop={8} style={{ alignSelf: "center" }}>
          <Text style={T.mute}>連線設定（{url.replace(/^https?:\/\//, "")}）</Text>
        </Pressable>
      )}
    </View>
  );
}

const st = StyleSheet.create({
  brand: { paddingTop: 18, paddingBottom: 4, gap: 4 },
  logoRow: { flexDirection: "row", alignItems: "center", gap: 12 },
  mark: { width: 44, height: 44, borderRadius: 12, backgroundColor: C.brand, alignItems: "center", justifyContent: "center" },
  markText: { color: "#fff", fontSize: 23, fontWeight: "800" },
  logo: { fontSize: 32, fontWeight: "800", color: C.ink, letterSpacing: 1 },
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
  row: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingVertical: 14,
    paddingHorizontal: 6,
    borderBottomWidth: 1,
    borderBottomColor: C.line,
  },
});
