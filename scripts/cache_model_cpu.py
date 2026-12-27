#!/usr/bin/env python3
"""Download WanGP model weights on a 0-GPU Kaggle CPU session.

Usage (inside a Kaggle CPU notebook, Internet ON):
    !git clone --depth=1 https://github.com/imursatyam/wangp-kaggle-telegram.git /kaggle/working/repo
    !python /kaggle/working/repo/scripts/cache_model_cpu.py --preset fast

Then save `/kaggle/working/wangp_cache` as a Private Kaggle Dataset
(via Notebook Output -> New Dataset, or `kaggle datasets create`).
Future GPU runs attach that Dataset and symlink it in <1 second with
`scripts/run_video_cli.py` — zero model download time!
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

# Verified upstream Hugging Face URLs from deepbeepmeep/WanGP defaults/
PRESET_FILES = {
    "fast": [
        # Wan 2.2 TI2V 5B (quantized INT8 for low VRAM T4)
        (
            "https://huggingface.co/DeepBeepMeep/Wan2.2/resolve/main/wan2.2_text2video_5B_quanto_mbf16_int8.safetensors",
            "wan2.2_text2video_5B_quanto_mbf16_int8.safetensors",
        ),
        # FastWan 5B 3-step LoRA
        (
            "https://huggingface.co/DeepBeepMeep/Wan2.2/resolve/main/loras_accelerators/Wan2_2_5B_FastWanFullAttn_lora_rank_128_bf16.safetensors",
            "loras_wan2_2_5B/Wan2_2_5B_FastWanFullAttn_lora_rank_128_bf16.safetensors",
        ),
    ],
    "ltx": [
        (
            "https://huggingface.co/Kijai/LTXV2_comfy/resolve/main/diffusion_models/ltx-2-19b-distilled_Q4_K_M.gguf",
            "ltx-2-19b-distilled_Q4_K_M.gguf",
        ),
    ],
}


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 1024 * 1024:
        print(f"[skip] Already exists: {dest.name} ({dest.stat().st_size / (1024**3):.2f} GB)")
        return
    print(f"[download] {dest.name} ...")
    # Prefer curl/aria2c with resume support for large Hugging Face files
    if shutil.which("curl"):
        cmd = ["curl", "-L", "-C", "-", "--fail", "--progress-bar", "-o", str(dest), url]
        subprocess.run(cmd, check=True)
    else:
        import urllib.request
        urllib.request.urlretrieve(url, dest)
    print(f"[ok] Saved {dest} ({dest.stat().st_size / (1024**3):.2f} GB)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Cache WanGP model weights on CPU for Private Kaggle Dataset")
    parser.add_argument("--preset", choices=sorted(PRESET_FILES.keys()), default="fast")
    parser.add_argument("--out-dir", default="/kaggle/working/wangp_cache/ckpts")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    files = PRESET_FILES[args.preset]
    for url, rel_path in files:
        download_file(url, out_dir / rel_path)

    # Write a small dataset-metadata.json helper in parent folder if absent
    dataset_root = out_dir.parent
    meta_path = dataset_root / "dataset-metadata.json"
    if not meta_path.exists():
        username = os.environ.get("KAGGLE_USERNAME", "YOUR_KAGGLE_USERNAME")
        meta = {
            "title": f"WanGP Model Cache ({args.preset})",
            "id": f"{username}/wangp-cache-{args.preset}",
            "licenses": [{"name": "other"}],
        }
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    print(f"\nDONE! Cached '{args.preset}' preset into: {out_dir}")
    print("Next step: save this folder as a Private Kaggle Dataset, then attach it to your GPU notebook.")


if __name__ == "__main__":
    main()
