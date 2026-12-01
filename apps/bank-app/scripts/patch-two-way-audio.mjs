// @speechmatics/expo-two-way-audio 0.1.2 的 iOS 權限程式用到舊版 ExpoModulesCore API（EXFatal、
// EXPermissionsMethodsDelegate + promise.resolver），在 Expo SDK 58 編不過。
// 這裡把麥克風權限改成直接用 AVAudioSession；音訊部分不動。npm install 後自動執行（postinstall），可重複執行。
import { existsSync, readFileSync, writeFileSync } from "node:fs";

const dir = "node_modules/@speechmatics/expo-two-way-audio/ios";
if (!existsSync(dir)) process.exit(0);

const mod = `${dir}/ExpoTwoWayAudioModule.swift`;
let s = readFileSync(mod, "utf8");
const start = s.indexOf('AsyncFunction("getMicrophonePermissionsAsync")');
const end = s.indexOf("// Define the events that can be emitted");
if (start > 0 && end > start && !s.includes("raozhaMicPermission")) {
  s =
    s.slice(0, start) +
    `AsyncFunction("getMicrophonePermissionsAsync") { () -> [String: Any] in
            return raozhaMicPermission()
        }

        AsyncFunction("requestMicrophonePermissionsAsync") { (promise: Promise) in
            AVAudioSession.sharedInstance().requestRecordPermission { _ in
                promise.resolve(raozhaMicPermission())
            }
        }

        ` +
    s.slice(end) +
    `

func raozhaMicPermission() -> [String: Any] {
    let p = AVAudioSession.sharedInstance().recordPermission
    let status = p == .granted ? "granted" : p == .denied ? "denied" : "undetermined"
    return ["status": status, "granted": p == .granted, "canAskAgain": p == .undetermined, "expires": "never"]
}
`;
  // 不再註冊舊的 permission requester
  s = s.replace(/OnCreate \{[\s\S]*?withPermissionsManager: permissionsManager\s*\)\s*\}/, "");
  if (!s.includes("import AVFoundation")) s = s.replace("import ExpoModulesCore", "import ExpoModulesCore\nimport AVFoundation");
  writeFileSync(mod, s);
  console.log("patched", mod);
}

const req = `${dir}/MicrophonePermissionRequester.swift`;
if (existsSync(req)) {
  writeFileSync(req, "// 已由 scripts/patch-two-way-audio.mjs 改用 AVAudioSession（見 ExpoTwoWayAudioModule.swift）\n");
  console.log("patched", req);
}
