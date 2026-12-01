// 共用樣式與元件。字級偏大（長輩用），按鈕至少 56pt 高。
// 色彩與形狀沿用客戶螢幕（design/customer.html、apps/web/app/customer/customer.css）：
// 米黃底、品牌深紅、白卡淡陰影、膠囊按鈕；品牌紅 ≠ 危險，錯誤與警示用 warn。
import type { ReactNode } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View, type ViewStyle } from "react-native";

export const C = {
  bg: "#fffaed", // --cream
  card: "#ffffff",
  ink: "#141a26", // --ink-900
  ink2: "#3a4150", // --ink-700
  mute: "#565656", // --ink-500
  line: "#dee2e6",
  brand: "#b3000e", // --brand-600
  brandDark: "#8f000b", // --brand-700
  brandSoft: "#ffeff0", // --brand-050
  ok: "#1f6b45",
  okSoft: "#e3f3ea",
  warn: "#8a4b00", // --warn-700
  warnMid: "#c77700", // --warn-500
  warnSoft: "#fff1d6",
  info: "#1d4f7a",
  infoSoft: "#e6eff7",
  bad: "#8a4b00", // 錯誤訊息：用 warn-700，不跟品牌紅混用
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
        <ActivityIndicator color={primary ? "#fff" : C.ink} />
      ) : (
        <Text style={[s.btnText, { color: primary ? "#fff" : C.ink }]}>{title}</Text>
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
  card: {
    backgroundColor: C.card,
    borderRadius: 20,
    padding: 18,
    shadowColor: "#141a26",
    shadowOpacity: 0.08,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 4 },
    elevation: 2,
  },
  btn: { minHeight: 58, borderRadius: 999, alignItems: "center", justifyContent: "center", paddingHorizontal: 24 },
  btnPrimary: { backgroundColor: C.brand },
  btnGhost: { backgroundColor: "#fff", borderWidth: 1.5, borderColor: C.ink },
  btnText: { fontSize: 20, fontWeight: "700" },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingVertical: 10 },
  headerTitle: { fontSize: 20, fontWeight: "700", color: C.ink },
  back: { width: 76 },
  backText: { fontSize: 18, color: C.brand, fontWeight: "600" },
});
