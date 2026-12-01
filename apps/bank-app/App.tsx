// 示範銀行（手機銀行模擬）：轉帳被暫停 → 行員電話確認（饒炸165 的電話通路）。
// 畫面切換用簡單的狀態；之後畫面變多再換 Expo Router。
import { StatusBar } from "expo-status-bar";
import { useState } from "react";
import { StyleSheet } from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import type { Customer, Home as HomeData, Transfer as TransferT } from "./src/api";
import { useCall } from "./src/call";
import { CallScreen } from "./src/screens/Call";
import { Home } from "./src/screens/Home";
import { Login } from "./src/screens/Login";
import { Result } from "./src/screens/Result";
import { Transfer } from "./src/screens/Transfer";
import { C } from "./src/ui";

type Screen =
  | { name: "login" }
  | { name: "home" }
  | { name: "transfer"; home: HomeData }
  | { name: "result"; transfer: TransferT };

export default function App() {
  const [me, setMe] = useState<Customer | null>(null);
  const [screen, setScreen] = useState<Screen>({ name: "login" });
  const home = () => setScreen({ name: "home" });
  const call = useCall(me?.id ?? null); // 登入後就等來電

  return (
    <SafeAreaProvider>
      <SafeAreaView style={st.root}>
        <StatusBar style="dark" />
        {screen.name === "login" || !me ? (
          <Login
            onLogin={(c) => {
              setMe(c);
              home();
            }}
          />
        ) : screen.name === "home" ? (
          <Home
            cid={me.id}
            onTransfer={(h) => setScreen({ name: "transfer", home: h })}
            onOpen={(t) => setScreen({ name: "result", transfer: t })}
            onLogout={() => {
              setMe(null);
              setScreen({ name: "login" });
            }}
          />
        ) : screen.name === "transfer" ? (
          <Transfer home={screen.home} onBack={home} onDone={(t) => setScreen({ name: "result", transfer: t })} />
        ) : (
          <Result cid={me.id} first={screen.transfer} onHome={home} />
        )}
        {me && call.info.state !== "none" && <CallScreen call={call} />}
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

const st = StyleSheet.create({
  root: { flex: 1, backgroundColor: C.bg, paddingHorizontal: 18 },
});
