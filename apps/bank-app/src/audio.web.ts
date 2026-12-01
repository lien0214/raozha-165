// 網頁版（demo 預覽、截圖）：沒有原生音訊模組，通話只有畫面、不出聲。
export const addExpoTwoWayAudioEventListener = (_e: string, _cb: (ev: { data: Uint8Array }) => void) => ({
  remove() {},
});
export const initialize = async () => {};
export const playPCMData = (_d: Uint8Array) => {};
export const requestMicrophonePermissionsAsync = async () => ({ granted: true });
export const tearDown = () => {};
export const toggleRecording = (_on: boolean) => {};
