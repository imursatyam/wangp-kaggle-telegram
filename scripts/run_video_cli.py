#!/usr/bin/env python3
"""Integrated single-command CLI for WanGP video generation -> Telegram.

Works cleanly inside an interactive Kaggle GPU notebook (no Gradio UI,
no browser refresh loss, no webhook conflict) OR in batch/headless mode.

Features:
- Auto-discovers any attached Kaggle Private Dataset containing `ckpts/`
  under `/kaggle/input/*` and symlinks files into writable `Wan2GP/ckpts/`
  in <1 second (0 copy time, 0 extra disk).
- Runs WanGP Python API (`shared/api.py`) directly — prompts can never be
  overwritten by UI dropdown switches.
- Fast FFmpeg crisp 1080x1920 vertical upscale (optional, on by default).
- Send-only Telegram (`sendMessage`, `editMessageText`, `sendDocument`):
  never polls `getUpdates`, so your Cloudflare Worker webhook stays intact!

Example (inside Kaggle GPU cell):
    !python /kaggle/working/repo/scripts/run_video_cli.py \
        --preset fast --sec 6 --res 704x1280 \
        --prompt "A young woman in a flowing ivory dress walking on a misty moonlit sea..."
"""

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

PRESETS = {
    "fast": {
        "label": "Wan 2.2 FastWan 5B (3 steps)",
        "model_type": "ti2v_2_2_fastwan",
        "default_res": "704x1280",
        "fps": 24,
        "steps": 3,
    },
    "hy": {
        "label": "HunyuanVideo 1.5 LightX2V (480p distilled)",
        "model_type": "hunyuan_1_5_480_t2v_lightx2v",
        "default_res": "480x832",
        "fps": 24,
        "steps": None,
    },
    "ltx": {
        "label": "LTX-2.0 Distilled GGUF Q4 (with audio)",
        "model_type": "ltx2_distilled_gguf_q4_k_m",
        "default_res": "480x832",
        "fps": 24,
        "steps": 8,
    },
    "ltx23": {
        "label": "LTX-2.3 Distilled GGUF Q4 (with audio)",
        "model_type": "ltx2_22B_distilled_gguf_q4_k_m",
        "default_res": "480x832",
        "fps": 24,
        "steps": 8,
    },
}

MAX_BOT_BYTES = 49 * 1024 * 1024


def load_secret(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if val:
        return val
    try:
        from kaggle_secrets import UserSecretsClient
        return (UserSecretsClient().get_secret(name) or "").strip()
    except Exception:
        return ""


def find_cached_ckpts(explicit: str | None) -> Path | None:
    if explicit:
        p = Path(explicit)
        return p if p.exists() else None
    input_root = Path("/kaggle/input")
    if not input_root.exists():
        return None
    for child in sorted(input_root.iterdir()):
        if not child.is_dir():
            continue
        ck = child / "ckpts"
        if ck.is_dir():
            return ck
        # Also allow dataset root containing .safetensors / .gguf directly
        if any(child.glob("*.safetensors")) or any(child.glob("*.gguf")):
            return child
    return None


def link_cached_files(cache_dir: Path, target_ckpts: Path) -> int:
    """Symlink every cached weight file into writable `target_ckpts` (0 copy)."""
    count = 0
    for src in cache_dir.rglob("*"):
        if not src.is_file():
            continue
        rel = src.relative_to(cache_dir)
        dst = target_ckpts / rel
        if dst.exists() or dst.is_symlink():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.symlink_to(src)
        count += 1
    return count


def tg_send(api: str, chat_id: str, text: str):
    if not api or not chat_id:
        return None
    try:
        import requests
        r = requests.post(f"{api}/sendMessage", data={"chat_id": chat_id, "text": text[:3900]}, timeout=20)
        if r.ok:
            return r.json().get("result", {}).get("message_id")
    except Exception as exc:
        print(f"[TG] sendMessage warning: {exc}", flush=True)
    return None


def tg_edit(api: str, chat_id: str, msg_id, text: str) -> None:
    if not api or not chat_id or not msg_id:
        return
    try:
        import requests
        requests.post(
            f"{api}/editMessageText",
            data={"chat_id": chat_id, "message_id": msg_id, "text": text[:3900]},
            timeout=20,
        )
    except Exception:
        pass


def tg_send_file(api: str, chat_id: str, path: Path, caption: str) -> bool:
    if not api or not chat_id:
        print("[TG] Skipped (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set).")
        return False
    size = path.stat().st_size
    if size > MAX_BOT_BYTES:
        tg_send(api, chat_id, f"Finished {path.name} ({size/(1024*1024):.1f} MB) — over Telegram Bot 50 MB limit.")
        return False
    import requests
    with path.open("rb") as f:
        r = requests.post(
            f"{api}/sendDocument",
            data={"chat_id": chat_id, "caption": caption[:900]},
            files={"document": (path.name, f)},
            timeout=300,
        )
    return r.ok


def ffmpeg_upscale_vertical(src: Path, out_dir: Path) -> Path:
    dst = out_dir / f"{src.stem}_1080p.mp4"
    cmd = [
        "ffmpeg", "-y", "-i", str(src),
        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,unsharp=5:5:0.7:5:5:0.0",
        "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart",
        str(dst),
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if res.returncode == 0 and dst.exists() and dst.stat().st_size > 0:
        return dst
    print(f"[FFmpeg] Upscale failed, keeping original: {res.stdout[-400:]}", flush=True)
    return src


def ensure_wangp_ready(repo_dir: Path, temp_ckpts: Path, cache_dir: Path | None) -> None:
    if not repo_dir.exists():
        print(f"Cloning WanGP into {repo_dir} ...", flush=True)
        subprocess.run(["git", "clone", "--depth=1", "https://github.com/deepbeepmeep/Wan2GP.git", str(repo_dir)], check=True)

    temp_ckpts.mkdir(parents=True, exist_ok=True)
    link_ckpts = repo_dir / "ckpts"
    if link_ckpts.is_symlink():
        if link_ckpts.resolve() != temp_ckpts.resolve():
            link_ckpts.unlink()
            link_ckpts.symlink_to(temp_ckpts)
    elif link_ckpts.exists():
        # Preserve any files already downloaded in place if it's a real dir
        pass
    else:
        link_ckpts.symlink_to(temp_ckpts)

    if cache_dir:
        linked = link_cached_files(cache_dir, link_ckpts)
        print(f"[cache] Found {cache_dir} -> symlinked {linked} file(s) into {link_ckpts} (0 copy!)", flush=True)
    else:
        print("[cache] No Private Dataset cache detected; WanGP will download missing weights to temp disk.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="WanGP direct CLI -> 1080x1920 upscale -> Telegram")
    parser.add_argument("--prompt", required=True, help="Video prompt")
    parser.add_argument("--preset", choices=sorted(PRESETS.keys()), default="fast")
    parser.add_argument("--res", default=None, help="Base resolution, e.g. 704x1280 or 480x832")
    parser.add_argument("--sec", type=int, default=6, help="Duration in seconds (2-12)")
    parser.add_argument("--no-upscale", action="store_true", help="Skip fast FFmpeg 1080x1920 upscale")
    parser.add_argument("--wangp-dir", default="/kaggle/working/Wan2GP")
    parser.add_argument("--ckpts-dir", default="/kaggle/tmp/WanGP/ckpts")
    parser.add_argument("--cache-dir", default=None, help="Optional path to read-only cached dataset ckpts")
    parser.add_argument("--out-dir", default="/kaggle/working/cli_out")
    parser.add_argument("--profile", default="4", help="WanGP memory profile (4 for Kaggle T4, 5 for low RAM)")
    parser.add_argument("--no-telegram", action="store_true", help="Skip Telegram notifications/upload")
    args = parser.parse_args()

    preset = PRESETS[args.preset]
    resolution = (args.res or preset["default_res"]).strip().lower()
    seconds = max(2, min(12, args.sec))
    fps = preset["fps"]
    frames = max(17, int(round((seconds * fps) / 8)) * 8 + 1)
    upscale = not args.no_upscale

    repo_dir = Path(args.wangp_dir)
    temp_ckpts = Path(args.ckpts_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    cache_dir = find_cached_ckpts(args.cache_dir)
    ensure_wangp_ready(repo_dir, temp_ckpts, cache_dir)

    api, chat_id = "", ""
    if not args.no_telegram:
        tok = load_secret("TELEGRAM_BOT_TOKEN")
        cid = load_secret("TELEGRAM_CHAT_ID")
        if tok and cid:
            api = f"https://api.telegram.org/bot{tok}"
            chat_id = cid

    sys.path.insert(0, str(repo_dir))
    os.chdir(repo_dir)
    from shared.api import init

    msg_id = tg_send(
        api, chat_id,
        f"[CLI] Starting [{args.preset}] {preset['label']}\n"
        f"Res: {resolution} | {seconds}s ({frames}f) | Upscale1080: {upscale}\n"
        f"Prompt: {args.prompt[:200]}",
    )

    session = init(root=repo_dir, cli_args=["--attention", "sdpa", "--profile", str(args.profile)])
    settings = dict(session.get_default_settings(preset["model_type"]) or {})
    settings.update({
        "model_type": preset["model_type"],
        "prompt": args.prompt.strip(),
        "resolution": resolution,
        "video_length": frames,
        "duration_seconds": seconds,
        "force_fps": fps,
    })
    if preset["steps"] is not None:
        settings["num_inference_steps"] = preset["steps"]

    print(f"Generating [{args.preset}] {preset['model_type']} | {resolution} | {seconds}s ({frames}f)", flush=True)
    t0 = time.time()
    job = session.submit_task(settings)
    last_log = 0.0
    for event in job.events.iter(timeout=0.5):
        if event.kind == "progress":
            now = time.time()
            if now - last_log >= 20:
                p = event.data
                elapsed = int(now - t0)
                phase = getattr(p, "phase", "working")
                pct = getattr(p, "progress", None)
                cur = getattr(p, "current_step", "?")
                tot = getattr(p, "total_steps", "?")
                pct_str = f"{pct*100:.0f}%" if isinstance(pct, (int, float)) and pct <= 1.0 else (f"{pct}%" if pct is not None else "")
                line = f"[CLI/{args.preset}] {phase} {pct_str} ({cur}/{tot}) | {elapsed//60}m{elapsed%60:02d}s"
                print(line, flush=True)
                tg_edit(api, chat_id, msg_id, line + f"\n{args.prompt[:120]}")
                last_log = now

    result = job.result()
    elapsed = int(time.time() - t0)
    if not result.success or not result.generated_files:
        errs = "; ".join(getattr(e, "message", str(e)) for e in (result.errors or []))
        tg_edit(api, chat_id, msg_id, f"[CLI] Failed after {elapsed//60}m{elapsed%60:02d}s: {errs[:500]}")
        raise RuntimeError(f"Generation failed: {errs}")

    for fstr in result.generated_files:
        src = Path(fstr)
        if not src.exists():
            continue
        final_path = ffmpeg_upscale_vertical(src, out_dir) if (upscale and src.suffix.lower() in {".mp4", ".webm", ".mov"}) else src
        size_mb = final_path.stat().st_size / (1024 * 1024)
        print(f"DONE: {final_path} ({size_mb:.1f} MB) in {elapsed//60}m{elapsed%60:02d}s", flush=True)
        ok = tg_send_file(api, chat_id, final_path, f"[CLI/{args.preset}] {elapsed//60}m{elapsed%60:02d}s | {args.prompt[:160]}")
        tg_edit(api, chat_id, msg_id, f"[CLI] Done in {elapsed//60}m{elapsed%60:02d}s! ({size_mb:.1f} MB) Sent: {ok}")


if __name__ == "__main__":
    main()
