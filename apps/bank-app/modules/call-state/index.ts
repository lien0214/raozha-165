// 是否正在通話（iOS CallKit）。原生模組不存在時（Expo Go、Android、網頁）回 false。
import { requireOptionalNativeModule } from "expo-modules-core";

type CallStateNative = { isOnCall(): boolean };
const native = requireOptionalNativeModule<CallStateNative>("CallState");

export function isOnCall(): boolean {
  try {
    return native?.isOnCall() ?? false;
  } catch {
    return false;
  }
}
