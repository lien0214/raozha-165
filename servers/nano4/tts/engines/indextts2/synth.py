import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common import run  # noqa: E402


def load():
    from indextts.infer_v2 import IndexTTS2
    return IndexTTS2(cfg_path="checkpoints/config.yaml", model_dir="checkpoints", use_fp16=True,
                     use_cuda_kernel=False, use_deepspeed=False)


def synth(m, text, ref_wav, ref_text, out):
    m.infer(spk_audio_prompt=ref_wav, text=text, output_path=out, verbose=False)


run("indextts2", load, synth)
