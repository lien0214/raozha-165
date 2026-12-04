import json,sys,wave,glob,os
import numpy as np
from faster_whisper import WhisperModel
m=WhisperModel(os.path.expanduser("~/remote/rao-zha-165/models_ct2/breeze-26"),device="cuda",compute_type="float16")
def load(f):
    w=wave.open(f);sr=w.getframerate();x=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").astype("float32")/32768
    x=x.reshape(-1,w.getnchannels()).mean(1);n=int(len(x)*16000/sr)
    return np.interp(np.linspace(0,len(x)-1,n),np.arange(len(x)),x).astype("float32")
out={}
for v in ("a","b"):
    for f in sorted(glob.glob(os.path.expanduser(f"~/remote/rao-zha-165/tts/nano/out-asrllm-{v}/*-v1.wav"))):
        segs,_=m.transcribe(load(f),language="zh",beam_size=5,vad_filter=True,condition_on_previous_text=False,without_timestamps=True)
        out[v+"|"+os.path.basename(f)[:-7]]="".join(s.text for s in segs)
json.dump(out,open(os.path.expanduser("~/remote/rao-zha-165/tts/nano/asrllm-asr.json"),"w"),ensure_ascii=False)
print(len(out))
