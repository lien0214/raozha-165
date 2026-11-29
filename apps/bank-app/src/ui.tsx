// 共用樣式與元件。字級偏大（長輩用），按鈕至少 56pt 高。
import type { ReactNode } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View, type ViewStyle } from "react-native";

export const C = {
  bg: "#f3f5f8",
  card: "#ffffff",
  ink: "#16202e",
  mute: "#5d6878",
  line: "#dde2ea",
  brand: "#0f3d6e",
  brandSoft: "#e6eef8",
  ok: "#127a52",
  okSoft: "#e3f5ec",
  warn: "#8a5a00",
  warnSoft: "#fff4d6",
  bad: "#b3261e",
};

export const T = StyleSheet.create({
  h1: { fontSize: 28, fontWeight: "700", color: C.ink },
  h2: { fontSize: 22, fontWeight: "700", color: C.ink },
  body: { fontSize: 19, color: C.ink, lineHeight: 28 },
  mute: { fontSize: 16, color: C.mute, lineHeight: 23 },
  big: { fontSize: 36, fontWeight: "700", color: C.ink, letterSpacing: -0.5 },
});

export function Card({ children, style }: { children: ReactNode; style?: ViewStyle }) {
  return <View style={[s.card, style]}>{children}</View>;
}

export function Button({
  title,
  onPress,
  kind = "primary",
  disabled,
  busy,
}: {
  title: string;
  onPress: () => void;
  kind?: "primary" | "ghost";
  disabled?: boolean;
  busy?: boolean;
}) {
  const primary = kind === "primary";
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      disabled={disabled || busy}
      style={({ pressed }) => [
        s.btn,
        primary ? s.btnPrimary : s.btnGhost,
        (disabled || busy) && { opacity: 0.45 },
        pressed && { opacity: 0.8 },
      ]}
    >
      {busy ? (
        <ActivityIndicator color={primary ? "#fff" : C.brand} />
      ) : (
        <Text style={[s.btnText, { color: primary ? "#fff" : C.brand }]}>{title}</Text>
      )}
    </Pressable>
  );
}

export function Header({ title, onBack }: { title: string; onBack?: () => void }) {
  return (
    <View style={s.header}>
      {onBack ? (
        <Pressable accessibilityRole="button" onPress={onBack} hitSlop={12} style={s.back}>
          <Text style={s.backText}>‹ 返回</Text>
        </Pressable>
      ) : (
        <View style={s.back} />
      )}
      <Text style={s.headerTitle}>{title}</Text>
      <View style={s.back} />
    </View>
  );
}

const s = StyleSheet.create({
  card: { backgroundColor: C.card, borderRadius: 16, padding: 18, borderWidth: 1, borderColor: C.line },
  btn: { minHeight: 58, borderRadius: 14, alignItems: "center", justifyContent: "center", paddingHorizontal: 20 },
  btnPrimary: { backgroundColor: C.brand },
  btnGhost: { backgroundColor: C.brandSoft },
  btnText: { fontSize: 20, fontWeight: "700" },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingVertical: 10 },
  headerTitle: { fontSize: 20, fontWeight: "700", color: C.ink },
  back: { width: 76 },
  backText: { fontSize: 18, color: C.brand, fontWeight: "600" },
});
