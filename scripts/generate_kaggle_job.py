#!/usr/bin/env python3
"""Generate a private Kaggle batch script + metadata for one WanGP video job.

Built for GitHub Actions -> kaggle kernels push.
Kaggle Secrets are NOT required because GitHub Actions pulls the finished MP4
via `kaggle kernels output` and sends it directly to Telegram.
"""

import json
import os
from pathlib import Path

PRESETS = {
    "fast": {
        "label": "Wan 2.2 FastWan 5B (3 steps)",
        "model_type": "ti2v_2_2_fastwan",
        "fps": 24,
        "steps": 3,
    },
    "hy": {
        "label": "HunyuanVideo 1.5 LightX2V (480p distilled)",
        "model_type": "hunyuan_1_5_480_t2v_lightx2v",
        "fps": 24,
        "steps": None,
    },
    "ltx": {
        "label": "LTX-2.0 Distilled GGUF Q4 (with audio)",
        "model_type": "ltx2_distilled_gguf_q4_k_m",
        "fps": 24,
        "steps": 8,
    },
    "ltx23": {
        "label": "LTX-2.3 Distilled GGUF Q4 (with audio)",
        "model_type": "ltx2_22B_distilled_gguf_q4_k_m",
        "fps": 24,
        "steps": 8,
    },
}

JOB_TEMPLATE = r'''# Auto-generated private Kaggle batch script (WanGP via shared/api.py)
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

JOB = json.loads(%(job_json_literal)s)
print("=== Job Config ===", flush=True)
print(json.dumps(JOB, indent=2), flush=True)

REPO_DIR = Path("/kaggle/working/Wan2GP")
TEMP_CKPTS = Path("/kaggle/tmp/WanGP/ckpts")
FINAL_OUT = Path("/kaggle/working/output_video.mp4")
TEMP_CKPTS.mkdir(parents=True, exist_ok=True)

def run(cmd, check=True):
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=check)

# 1. System dependencies + WanGP source
run(["apt-get", "update", "-y", "-qq"], check=False)
run(["apt-get", "install", "-y", "-qq", "ffmpeg", "libgl1", "libglib2.0-0"], check=False)

if not REPO_DIR.exists():
    run(["git", "clone", "--depth=1", "https://github.com/deepbeepmeep/Wan2GP.git", str(REPO_DIR)])
else:
    run(["git", "-C", str(REPO_DIR), "fetch", "origin"])
    run(["git", "-C", str(REPO_DIR), "reset", "--hard", "origin/main"])

# Symlink heavy checkpoints to /kaggle/tmp so /kaggle/working stays small
link_ckpts = REPO_DIR / "ckpts"
if link_ckpts.is_symlink():
    link_ckpts.unlink()
elif link_ckpts.exists():
    shutil.rmtree(link_ckpts)
link_ckpts.symlink_to(TEMP_CKPTS)

# 2. Match PyTorch 2.10 CUDA wheel to Kaggle driver (pairs with torchcodec==0.10.0)
cuda_index = "https://download.pytorch.org/whl/cu128"
try:
    smi = subprocess.check_output(["nvidia-smi"], text=True, stderr=subprocess.STDOUT)
    m = re.search(r"CUDA Version:\s*(\d+)\.(\d+)", smi)
    if m:
        major, minor = int(m.group(1)), int(m.group(2))
        print(f"Detected driver CUDA {major}.{minor}", flush=True)
        if major >= 13:
            cuda_index = "https://download.pytorch.org/whl/cu130"
        elif (major, minor) >= (12, 8):
            cuda_index = "https://download.pytorch.org/whl/cu128"
        else:
            cuda_index = "https://download.pytorch.org/whl/cu126"
except Exception as exc:
    print(f"nvidia-smi check skipped: {exc}", flush=True)

run([sys.executable, "-m", "pip", "install", "-q", "--upgrade", "pip"])
run([
    sys.executable, "-m", "pip", "install", "-q",
    "torch==2.10.0", "torchvision==0.25.0", "torchaudio==2.10.0",
    "--index-url", cuda_index,
])
run([sys.executable, "-m", "pip", "install", "-q", "-r", str(REPO_DIR / "requirements.txt")])

# 3. Generate video via WanGP Python API (no Gradio needed)
sys.path.insert(0, str(REPO_DIR))
os.chdir(REPO_DIR)
from shared.api import init

session = init(root=REPO_DIR, cli_args=["--attention", "sdpa", "--profile", "4"])

fps = int(JOB["fps"])
seconds = int(JOB["seconds"])
frames = max(17, int(round((seconds * fps) / 8)) * 8 + 1)

settings = dict(session.get_default_settings(JOB["model_type"]) or {})
settings.update({
    "model_type": JOB["model_type"],
    "prompt": JOB["prompt"],
    "resolution": JOB["resolution"],
    "video_length": frames,
    "duration_seconds": seconds,
    "force_fps": fps,
})
if JOB.get("steps") is not None:
    settings["num_inference_steps"] = int(JOB["steps"])

print(f"Submitting task: {JOB['model_type']} | {JOB['resolution']} | {seconds}s ({frames}f)", flush=True)
t0 = time.time()
job = session.submit_task(settings)
last_log = 0.0
for event in job.events.iter(timeout=0.5):
    if event.kind == "progress":
        now = time.time()
        if now - last_log >= 20:
            p = event.data
            phase = getattr(p, "phase", "working")
            pct = getattr(p, "progress", None)
            cur = getattr(p, "current_step", "?")
            tot = getattr(p, "total_steps", "?")
            print(f"[progress] {phase} pct={pct} step={cur}/{tot} elapsed={int(now - t0)}s", flush=True)
            last_log = now

result = job.result()
elapsed = int(time.time() - t0)
print(f"Finished in {elapsed}s | success={result.success}", flush=True)

if not result.success or not result.generated_files:
    errs = "; ".join(getattr(e, "message", str(e)) for e in (result.errors or []))
    raise RuntimeError(f"WanGP generation failed: {errs}")

src = Path(result.generated_files[0])
if not src.exists():
    # Fallback search in WanGP outputs directory
    candidates = sorted((REPO_DIR / "outputs").rglob("*.mp4"), key=lambda x: x.stat().st_mtime, reverse=True)
    if not candidates:
        raise FileNotFoundError(f"Expected generated file missing: {src}")
    src = candidates[0]

print(f"Raw output: {src} ({src.stat().st_size / (1024*1024):.1f} MB)", flush=True)

# 4. Optional fast FFmpeg crisp upscale to 1080x1920 vertical
if JOB.get("upscale_1080", True):
    cmd = [
        "ffmpeg", "-y", "-i", str(src),
        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,unsharp=5:5:0.7:5:5:0.0",
        "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart",
        str(FINAL_OUT),
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if res.returncode != 0 or not FINAL_OUT.exists():
        print(f"FFmpeg upscale failed, copying raw video instead: {res.stdout[-500:]}", flush=True)
        shutil.copy2(src, FINAL_OUT)
else:
    shutil.copy2(src, FINAL_OUT)

print(f"Saved final output: {FINAL_OUT} ({FINAL_OUT.stat().st_size / (1024*1024):.1f} MB)", flush=True)
# Save small metadata summary for GitHub Actions Telegram caption
Path("/kaggle/working/job_summary.json").write_text(json.dumps({
    "job_id": JOB.get("job_id", ""),
    "preset": JOB["preset"],
    "model_type": JOB["model_type"],
    "resolution": JOB["resolution"],
    "seconds": seconds,
    "frames": frames,
    "elapsed_seconds": elapsed,
    "upscale_1080": bool(JOB.get("upscale_1080", True)),
    "size_mb": round(FINAL_OUT.stat().st_size / (1024 * 1024), 2),
}, indent=2))
print("DONE — exiting so Kaggle stops GPU automatically.", flush=True)
'''


def main() -> None:
    username = os.environ["KAGGLE_USERNAME"].strip()
    slug = os.environ.get("KAGGLE_KERNEL_SLUG", "wangp-auto-job").strip()
    job_id = os.environ.get("JOB_ID", "").strip()
    prompt = os.environ["JOB_PROMPT"].strip()
    if not prompt:
        raise ValueError("JOB_PROMPT must not be empty")

    preset_key = os.environ.get("JOB_PRESET", "fast").strip().lower()
    if preset_key not in PRESETS:
        preset_key = "fast"
    preset = PRESETS[preset_key]

    resolution = os.environ.get("JOB_RESOLUTION", "704x1280").strip().lower()
    if "x" not in resolution:
        resolution = "704x1280"

    try:
        seconds = max(2, min(12, int(os.environ.get("JOB_SECONDS", "6"))))
    except ValueError:
        seconds = 6

    upscale_raw = os.environ.get("JOB_UPSCALE_1080", "true").strip().lower()
    upscale_1080 = upscale_raw in ("1", "true", "yes", "on")

    job = {
        "job_id": job_id,
        "prompt": prompt,
        "preset": preset_key,
        "model_type": preset["model_type"],
        "label": preset["label"],
        "resolution": resolution,
        "seconds": seconds,
        "fps": preset["fps"],
        "steps": preset["steps"],
        "upscale_1080": upscale_1080,
    }

    out_dir = Path("kaggle_job")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Encode JSON as a Python string literal so quotes/newlines/emojis are 100% safe
    job_json_literal = repr(json.dumps(job, ensure_ascii=False))
    script_code = JOB_TEMPLATE % {"job_json_literal": job_json_literal}
    (out_dir / "job.py").write_text(script_code, encoding="utf-8")

    # machine_shape: NvidiaTeslaT4 is required to allocate GPU T4 x2 (not P100)
    metadata = {
        "id": f"{username}/{slug}",
        "title": "WanGP Auto Video Job",
        "code_file": "job.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": True,
        "enable_internet": True,
        "machine_shape": "NvidiaTeslaT4",
        "dataset_sources": [],
        "competition_sources": [],
        "kernel_sources": [],
        "model_sources": [],
    }
    (out_dir / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Generated {out_dir / 'job.py'} and {out_dir / 'kernel-metadata.json'} for {username}/{slug}")


if __name__ == "__main__":
    main()
