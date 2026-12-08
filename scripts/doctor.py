"""Check that reverse-music can run here, and say how to fix what's missing.

Usage: python -I doctor.py [--fetch-models]
--fetch-models downloads the model weights now (about 3 GB) instead of on the first song."""
import importlib
import os
import shutil
import subprocess
import sys

os.environ.setdefault("HF_HUB_VERBOSITY", "error")
PKGS = [("numpy", "numpy"), ("scipy", "scipy"), ("soundfile", "soundfile"), ("librosa", "librosa"),
        ("matplotlib", "matplotlib"), ("faster_whisper", "faster-whisper"), ("yt_dlp", "yt-dlp"),
        ("demucs", "demucs"), ("torch", "torch"), ("transformers", "transformers")]
SETUP = "uv pip install -r scripts/requirements.txt --torch-backend cpu"


def main():
    bad = []
    v = sys.version_info
    print(f"python {v.major}.{v.minor}.{v.micro}", "ok" if (3, 10) <= (v.major, v.minor) <= (3, 13) else "(3.12 is the tested version)")
    for tool, fix in (("ffmpeg", "brew install ffmpeg / winget install Gyan.FFmpeg / apt install ffmpeg"),
                      ("ffprobe", "comes with ffmpeg")):
        if shutil.which(tool):
            print(f"{tool}: ok")
        else:
            print(f"{tool}: MISSING -> {fix}")
            bad.append(tool)
    if shutil.which("node") or shutil.which("deno"):
        print("node/deno: ok (YouTube downloads)")
    else:
        print("node/deno: missing -> YouTube links may fail; brew install node / winget install OpenJS.NodeJS.LTS. "
              "Local files work without it.")
    for mod, pip in PKGS:
        try:
            importlib.import_module(mod)
            print(f"{pip}: ok")
        except Exception as e:  # noqa: BLE001
            print(f"{pip}: MISSING ({type(e).__name__}) -> {SETUP}")
            bad.append(pip)
    if "--fetch-models" in sys.argv and not bad:
        print("\nfetching models (about 3 GB the first time) ...")
        from demucs.pretrained import get_model
        get_model("htdemucs_6s")
        print("Demucs htdemucs_6s: ok")
        from faster_whisper import WhisperModel
        WhisperModel("medium", device="cpu", compute_type="int8")
        print("Whisper medium: ok")
        from transformers import ASTForAudioClassification, AutoFeatureExtractor, ClapModel, ClapProcessor
        AutoFeatureExtractor.from_pretrained("MIT/ast-finetuned-audioset-10-10-0.4593")
        ASTForAudioClassification.from_pretrained("MIT/ast-finetuned-audioset-10-10-0.4593")
        print("AST: ok")
        ClapProcessor.from_pretrained("laion/larger_clap_general")
        ClapModel.from_pretrained("laion/larger_clap_general")
        print("CLAP: ok")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True) if shutil.which("ffmpeg") else None
    if r and "ebur128" not in r.stdout:
        print("ffmpeg: this build has no ebur128 filter -> loudness won't be measured; install a full ffmpeg build")
        bad.append("ebur128")
    print("\n" + ("Ready." if not bad else "Not ready: fix " + ", ".join(bad) + " and run this again."))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
