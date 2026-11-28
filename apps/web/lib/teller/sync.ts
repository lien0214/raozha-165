/* 行員端 ↔ 客戶螢幕：同一台電腦兩個分頁用 BroadcastChannel 同步（Demo 用）。
   之後接後端時，改成兩邊都訂閱 api 的 session 事件（WebSocket），訊息格式不變。 */
import type { CustomerView } from "./engine";

export const CHANNEL = "raozha165-counter-03";

/* 客戶螢幕只能做三件事：同意／不同意錄音、看完了 */
export type CustomerAction = "consentYes" | "consentNo" | "customerRead";
export type CustomerMsg = { type: "hello" } | { type: "action"; name: CustomerAction };
export type TellerMsg = { type: "view"; view: CustomerView };
