// 通話音訊（原生）：@speechmatics/expo-two-way-audio。網頁版用 audio.web.ts（Web Audio，同一組介面）。
export {
  addExpoTwoWayAudioEventListener,
  initialize,
  playPCMData,
  requestMicrophonePermissionsAsync,
  tearDown,
  toggleRecording,
} from "@speechmatics/expo-two-way-audio";
