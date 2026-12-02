import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common import run  # noqa: E402

MODEL_ID = os.environ.get("VOXCPM_ID", "openbmb/VoxCPM1.5")


def load():
    from voxcpm import VoxCPM
    return VoxCPM.from_pretrained(MODEL_ID)


def synth(m, text, ref_wav, ref_text, out):
    import soundfile as sf
    wav = m.generate(text=text, prompt_wav_path=ref_wav, prompt_text=ref_text,
                     cfg_value=2.0, inference_timesteps=10)
    sf.write(out, wav, m.tts_model.sample_rate)


run("voxcpm", load, synth)
