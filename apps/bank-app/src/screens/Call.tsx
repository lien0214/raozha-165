// 來電與通話畫面（蓋在其他畫面上面）。來電顯示是銀行 App 內的通話，不是一般電話：
// 客戶只會在自己登入的示範銀行 App 裡接到，不用擔心有人冒充銀行打來。
import { useEffect, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import type { useCall } from "../call";
import { C, T } from "../ui";

export function CallScreen({ call }: { call: ReturnType<typeof useCall> }) {
  const { info, muted, setMuted, answer, hangup, dismiss, err } = call;
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  const secs = info.since ? Math.max(0, Math.floor(now / 1000 - info.since)) : 0;
  const clock = `${String(Math.floor(secs / 60)).padStart(2, "0")}:${String(secs % 60).padStart(2, "0")}`;

  return (
    <View style={st.cover} accessibilityViewIsModal>
      <View style={st.top}>
        <View style={st.mark}>
          <Text style={st.markText}>示</Text>
        </View>
        <Text style={st.who}>示範銀行 客服專員</Text>
        <Text style={st.sub}>
          {info.state === "ringing"
            ? "App 內來電・想跟您確認剛才的轉帳"
            : info.state === "connected"
              ? `通話中 ${clock}`
              : info.ended_by === "customer"
                ? "您已掛斷"
                : "通話已結束"}
        </Text>
        {info.state === "ringing" && (
          <Text style={st.note}>這通電話是在您登入的示範銀行 App 裡打來的。銀行不會要您改用其他方式轉帳。</Text>
        )}
        {err ? <Text style={st.err}>{err}</Text> : null}
      </View>

      {info.state === "ringing" && (
        <View style={st.row}>
          <Round label="拒接" color="#fff" bg={C.mute} onPress={hangup} glyph="✕" />
          <Round label="接聽" color="#fff" bg={C.ok} onPress={answer} glyph="✆" />
        </View>
      )}
      {info.state === "connected" && (
        <View style={st.row}>
          <Round
            label={muted ? "取消靜音" : "靜音"}
            color={muted ? "#fff" : C.ink}
            bg={muted ? C.ink : "#fff"}
            onPress={() => setMuted(!muted)}
            glyph={muted ? "🔇" : "🎙"}
            border
          />
          <Round label="掛斷" color="#fff" bg={C.brand} onPress={hangup} glyph="✕" />
        </View>
      )}
      {info.state === "ended" && (
        <Pressable accessibilityRole="button" onPress={dismiss} style={st.back}>
          <Text style={st.backText}>回到 App</Text>
        </Pressable>
      )}
    </View>
  );
}

function Round({
  label,
  glyph,
  color,
  bg,
  onPress,
  border,
}: {
  label: string;
  glyph: string;
  color: string;
  bg: string;
  onPress: () => void;
  border?: boolean;
}) {
  return (
    <View style={{ alignItems: "center", gap: 8 }}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={label}
        onPress={onPress}
        style={({ pressed }) => [
          st.round,
          { backgroundColor: bg },
          border && { borderWidth: 1.5, borderColor: C.ink },
          pressed && { opacity: 0.75 },
        ]}
      >
        <Text style={[st.glyph, { color }]}>{glyph}</Text>
      </Pressable>
      <Text style={T.body}>{label}</Text>
    </View>
  );
}

const st = StyleSheet.create({
  cover: {
    ...StyleSheet.absoluteFill,
    backgroundColor: C.bg,
    justifyContent: "space-between",
    paddingTop: 90,
    paddingBottom: 70,
    paddingHorizontal: 28,
    zIndex: 10,
  },
  top: { alignItems: "center", gap: 12 },
  mark: { width: 84, height: 84, borderRadius: 22, backgroundColor: C.brand, alignItems: "center", justifyContent: "center" },
  markText: { color: "#fff", fontSize: 44, fontWeight: "800" },
  who: { fontSize: 30, fontWeight: "800", color: C.ink, marginTop: 8 },
  sub: { fontSize: 20, color: C.ink2, fontVariant: ["tabular-nums"] },
  note: { fontSize: 16, color: C.mute, textAlign: "center", lineHeight: 23, marginTop: 8 },
  err: { fontSize: 17, color: C.bad, textAlign: "center" },
  row: { flexDirection: "row", justifyContent: "space-around" },
  round: { width: 78, height: 78, borderRadius: 39, alignItems: "center", justifyContent: "center" },
  glyph: { fontSize: 30, fontWeight: "700" },
  back: { minHeight: 58, borderRadius: 999, borderWidth: 1.5, borderColor: C.ink, alignItems: "center", justifyContent: "center" },
  backText: { fontSize: 20, fontWeight: "700", color: C.ink },
});
