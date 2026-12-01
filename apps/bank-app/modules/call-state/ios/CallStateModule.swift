import CallKit
import ExpoModulesCore

// 是否正在通話（電話、或用 CallKit 的網路電話如 LINE）。只回傳是／否：不讀通話對象、號碼或內容。
// 示範銀行 App 自己的通話走 WebSocket，不經過 CallKit，所以不會被算進來。
public class CallStateModule: Module {
  private let observer = CXCallObserver()

  public func definition() -> ModuleDefinition {
    Name("CallState")

    Function("isOnCall") { () -> Bool in
      return self.observer.calls.contains { !$0.hasEnded }
    }
  }
}
