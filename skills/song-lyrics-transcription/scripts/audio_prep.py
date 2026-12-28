"""Audio preparation, separation, slow-down slicing, and lyric validation CLI."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

DEFAULT_MODEL = "htdemucs"
RELATIVE_CHECKPOINT_FALLBACK = Path("jp_lyrics_tool") / "models" / "htdemucs" / "955717e8.safetensors"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

TRACK_A_BASE = "highpass=f=180,lowpass=f=6500,equalizer=f=2800:width_type=h:width=1200:g=5,dynaudnorm"
TRACK_FILTERS = {
    "A": TRACK_A_BASE,
    "B": (
        "highpass=f=850,"
        "equalizer=f=2700:width_type=h:width=1000:g=6.5,"
        "equalizer=f=4900:width_type=h:width=1600:g=6.5,"
        "dynaudnorm"
    ),
    "C": (
        "highpass=f=450,lowpass=f=5200,"
        "equalizer=f=1800:width_type=h:width=900:g=5,"
        "equalizer=f=3400:width_type=h:width=1200:g=6,"
        "dynaudnorm"
    ),
    "orig": "dynaudnorm",
}
DEFAULT_TEMPOS = {
    "A": 0.60,
    "B": 0.55,
    "C": 0.52,
    "orig": 0.55,
}
LRC_TIME_RE = re.compile(r"^\[(\d{2,}):(\d{2})(?:\.(\d{1,3}))?\]")


def _ensure_torch_dll_path() -> None:
    if sys.platform == "win32":
        torch_lib = Path(sys.prefix) / "Lib" / "site-packages" / "torch" / "lib"
        if torch_lib.is_dir():
            os.environ["PATH"] = str(torch_lib) + os.pathsep + os.environ.get("PATH", "")
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(str(torch_lib))


def get_ffmpeg_exe() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name).strip().rstrip(".")
    return cleaned or "track"


def extract_song_id(url: str | None, song_id: str | None) -> str:
    if song_id:
        raw = song_id.strip()
        if raw.isdigit():
            return raw
        match = re.search(r"id=(\d+)", raw)
        if match:
            return match.group(1)
        raise ValueError(f"Could not extract numeric song id from --id: {song_id}")
    if url:
        raw = url.strip()
        if raw.isdigit():
            return raw
        match = re.search(r"id=(\d+)", raw)
        if match:
            return match.group(1)
        raise ValueError(f"Could not extract numeric song id from --url: {url}")
    raise ValueError("Provide either --url or --id.")


def _fetch_json(url: str, timeout: int = 20) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _download_file(url: str, dest: Path, timeout: int = 60) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp, dest.open("wb") as out:
        shutil.copyfileobj(resp, out)


def _load_demucs_model(checkpoint_arg: str, model_name: str, device: str):
    from demucs.hf import get_hf_model, load_safetensors_model

    if checkpoint_arg:
        ckpt_path = Path(checkpoint_arg).expanduser().resolve()
        if not ckpt_path.is_file():
            raise FileNotFoundError(f"Demucs checkpoint not found: {ckpt_path}")
        model = load_safetensors_model(ckpt_path)
    else:
        local_fallback = Path.cwd() / RELATIVE_CHECKPOINT_FALLBACK
        if local_fallback.is_file():
            model = load_safetensors_model(local_fallback)
        else:
            model = get_hf_model(model_name)

    model = model.to(device)
    model.eval()
    return model


def cmd_resolve(args: argparse.Namespace) -> int:
    sid = extract_song_id(args.url, args.id)
    detail_url = f"https://music.163.com/api/song/detail/?id={sid}&ids=[{sid}]"
    lyric_url = f"https://music.163.com/api/song/lyric?id={sid}&lv=1&tv=1"

    detail = _fetch_json(detail_url)
    songs = detail.get("songs") or []
    if not songs:
        raise RuntimeError(f"No song detail returned for id={sid}")
    song = songs[0]

    title = song.get("name", "").strip()
    artists_list = [a.get("name", "").strip() for a in (song.get("artists") or []) if a.get("name")]
    artists = ", ".join(artists_list) if artists_list else "Unknown"
    album = (song.get("album") or {}).get("name", "").strip()
    filename = f"{sanitize_filename(f'{artists} - {title}')}.mp3"

    lyric_data = _fetch_json(lyric_url)
    lrc_text = ((lyric_data.get("lrc") or {}).get("lyric") or "").strip()
    has_lrc = bool(lrc_text)
    lrc_preview = "\n".join(lrc_text.splitlines()[:8]) if has_lrc else ""

    mp3_path = ""
    if args.download_dir:
        target = Path(args.download_dir).resolve() / filename
        if not target.exists() or target.stat().st_size == 0:
            media_url = f"https://music.163.com/song/media/outer/url?id={sid}.mp3"
            _download_file(media_url, target)
        mp3_path = str(target)

    payload = {
        "id": sid,
        "title": title,
        "artists": artists,
        "album": album,
        "filename": filename,
        "mp3_path": mp3_path,
        "has_netease_lrc": has_lrc,
        "lrc_preview": lrc_preview,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def _run_ffmpeg(ffmpeg_exe: str, cmd_args: list[str]) -> None:
    cmd = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error", *cmd_args]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg failed ({proc.returncode}): {proc.stderr.strip()}")


def _compute_active_segments(
    samples,
    sample_rate: int,
    rms_thresh: float,
    merge_gap: float,
) -> tuple[float, list[list[float]]]:
    import numpy as np

    if samples.ndim > 1:
        mono = samples.mean(axis=1)
    else:
        mono = samples

    win = max(1, int(sample_rate))
    n_wins = len(mono) // win
    if n_wins == 0:
        rms = np.array([float(np.sqrt(np.mean(mono**2)))] if len(mono) else [0.0])
    else:
        trimmed = mono[: n_wins * win].reshape(n_wins, win)
        rms = np.sqrt(np.mean(trimmed**2, axis=1))
        if len(mono) % win:
            tail = mono[n_wins * win :]
            rms = np.append(rms, float(np.sqrt(np.mean(tail**2))))

    peak_rms = float(rms.max()) if len(rms) else 0.0
    duration = len(mono) / float(sample_rate)

    raw_intervals: list[list[float]] = []
    start_idx = None
    for idx, val in enumerate(rms):
        if val > rms_thresh:
            if start_idx is None:
                start_idx = idx
        elif start_idx is not None:
            raw_intervals.append([float(start_idx), min(float(idx), duration)])
            start_idx = None
    if start_idx is not None:
        raw_intervals.append([float(start_idx), duration])

    merged: list[list[float]] = []
    for seg_start, seg_end in raw_intervals:
        if merged and (seg_start - merged[-1][1]) <= merge_gap:
            merged[-1][1] = seg_end
        else:
            merged.append([round(seg_start, 2), round(seg_end, 2)])

    return round(peak_rms, 4), merged


def _build_p1_windows(
    active_segments: list[list[float]],
    duration: float,
    slice_len: float,
    overlap: float,
) -> list[tuple[float, float]]:
    windows: list[tuple[float, float]] = []
    step = max(5.0, slice_len - overlap)
    for seg_start, seg_end in active_segments:
        cur = max(0.0, seg_start)
        end = min(duration, seg_end)
        if end - cur <= slice_len:
            windows.append((round(cur, 2), round(end, 2)))
            continue
        while cur < end:
            win_end = min(end, cur + slice_len)
            windows.append((round(cur, 2), round(win_end, 2)))
            if win_end >= end:
                break
            cur += step
    return windows


def cmd_separate(args: argparse.Namespace) -> int:
    _ensure_torch_dll_path()
    import soundfile as sf

    input_path = Path(args.input).resolve()
    if not input_path.is_file():
        raise FileNotFoundError(f"Input audio not found: {input_path}")

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg_exe = get_ffmpeg_exe()

    vocals_wav = out_dir / f"{input_path.stem}_vocals.wav"
    if args.force or not vocals_wav.exists() or vocals_wav.stat().st_size == 0:
        import numpy as np
        import torch
        from demucs.apply import apply_model

        norm_wav = out_dir / "input_normalized.wav"
        _run_ffmpeg(
            ffmpeg_exe,
            ["-i", str(input_path), "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", str(norm_wav)],
        )

        audio_np, sr = sf.read(str(norm_wav), dtype="float32", always_2d=True)
        wav = torch.from_numpy(audio_np.T)  # [channels, samples]

        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = _load_demucs_model(args.checkpoint, args.model, device)

        ref = wav.mean(0)
        mean = ref.mean()
        std = ref.std().clamp_min(1e-8)
        wav_norm = ((wav - mean) / std).unsqueeze(0)

        with torch.no_grad():
            sources = apply_model(
                model,
                wav_norm,
                shifts=args.shifts,
                split=True,
                overlap=0.25,
                device=device,
            )[0]

        sources = sources * std + mean
        vocal_idx = model.sources.index("vocals")
        vocals_tensor = sources[vocal_idx].cpu().numpy().T
        vocals_tensor = np.clip(vocals_tensor, -1.0, 1.0)
        sf.write(str(vocals_wav), vocals_tensor, sr, subtype="PCM_16")

    vocal_samples, sample_rate = sf.read(str(vocals_wav), dtype="float32", always_2d=True)
    duration = round(len(vocal_samples) / float(sample_rate), 2)
    peak_rms, active_segments = _compute_active_segments(
        vocal_samples,
        sample_rate,
        rms_thresh=args.rms_thresh,
        merge_gap=args.merge_gap,
    )

    slices_dir = out_dir / "slices_p1"
    slices_dir.mkdir(parents=True, exist_ok=True)
    windows = _build_p1_windows(active_segments, duration, args.slice_len, args.overlap)

    p1_slices: list[dict] = []
    for idx, (win_start, win_end) in enumerate(windows, start=1):
        slice_path = slices_dir / f"P1_{idx:02d}.mp3"
        seg_dur = round(max(0.1, win_end - win_start), 2)
        _run_ffmpeg(
            ffmpeg_exe,
            [
                "-ss",
                f"{win_start:.2f}",
                "-t",
                f"{seg_dur:.2f}",
                "-i",
                str(vocals_wav),
                "-af",
                TRACK_A_BASE,
                "-codec:a",
                "libmp3lame",
                "-b:a",
                "128k",
                str(slice_path),
            ],
        )
        p1_slices.append({"path": str(slice_path), "start": win_start, "end": win_end})

    payload = {
        "vocals_wav": str(vocals_wav),
        "duration_sec": duration,
        "sample_rate": sample_rate,
        "peak_1s_rms": peak_rms,
        "active_segments": active_segments,
        "p1_slices": p1_slices,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def cmd_slice_slow(args: argparse.Namespace) -> int:
    if args.end <= args.start:
        raise ValueError(f"--end ({args.end}) must be greater than --start ({args.start}).")
    if args.tempo is not None and args.tempo < 0.50:
        raise ValueError(f"--tempo ({args.tempo}) must be >= 0.50 for a single FFmpeg atempo filter.")

    tracks = [t.strip() for t in args.tracks.split(",") if t.strip()]
    valid_tracks = set(TRACK_FILTERS.keys())
    for t in tracks:
        if t not in valid_tracks:
            raise ValueError(f"Unsupported track '{t}'. Choose from: A, B, C, orig.")

    vocals_path = Path(args.vocals).resolve()
    if not vocals_path.is_file():
        raise FileNotFoundError(f"Vocals WAV not found: {vocals_path}")

    orig_path = Path(args.orig).resolve() if args.orig else None
    if "orig" in tracks:
        if not orig_path or not orig_path.is_file():
            raise FileNotFoundError("--orig must point to an existing audio file when track 'orig' is requested.")

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg_exe = get_ffmpeg_exe()
    dur = round(args.end - args.start, 2)
    safe_name = sanitize_filename(args.name)

    created: list[dict] = []
    for t in tracks:
        tempo = args.tempo if args.tempo is not None else DEFAULT_TEMPOS[t]
        if tempo < 0.50:
            raise ValueError(f"Tempo {tempo} for track '{t}' must be >= 0.50.")
        src = orig_path if t == "orig" else vocals_path
        af_chain = f"{TRACK_FILTERS[t]},atempo={tempo:.2f}"
        out_file = out_dir / f"{safe_name}_{t}.mp3"
        _run_ffmpeg(
            ffmpeg_exe,
            [
                "-ss",
                f"{args.start:.2f}",
                "-t",
                f"{dur:.2f}",
                "-i",
                str(src),
                "-af",
                af_chain,
                "-codec:a",
                "libmp3lame",
                "-b:a",
                "128k",
                str(out_file),
            ],
        )
        created.append(
            {
                "track": t,
                "tempo": tempo,
                "start": args.start,
                "end": args.end,
                "path": str(out_file),
            }
        )

    print(json.dumps(created, ensure_ascii=False, indent=2))
    return 0


def _parse_lrc_timestamp(line: str) -> float | None:
    match = LRC_TIME_RE.match(line.strip())
    if not match:
        return None
    mins = int(match.group(1))
    secs = int(match.group(2))
    frac_raw = match.group(3)
    if frac_raw is None:
        frac = 0.0
    else:
        frac = int(frac_raw) / (10 ** len(frac_raw))
    return round(mins * 60.0 + secs + frac, 3)


def cmd_validate(args: argparse.Namespace) -> int:
    txt_path = Path(args.txt).resolve()
    lrc_path = Path(args.lrc).resolve()
    errors: list[str] = []
    txt_bytes = 0
    lrc_bytes = 0
    cues: list[float] = []

    if not txt_path.is_file():
        errors.append(f"Missing TXT file: {txt_path}")
    else:
        txt_bytes = txt_path.stat().st_size
        if txt_bytes == 0:
            errors.append(f"TXT file is empty: {txt_path}")
        else:
            try:
                txt_content = txt_path.read_text(encoding="utf-8")
                if not txt_content.strip():
                    errors.append(f"TXT file contains only whitespace: {txt_path}")
            except UnicodeDecodeError as exc:
                errors.append(f"TXT file is not valid UTF-8: {exc}")

    if not lrc_path.is_file():
        errors.append(f"Missing LRC file: {lrc_path}")
    else:
        lrc_bytes = lrc_path.stat().st_size
        if lrc_bytes == 0:
            errors.append(f"LRC file is empty: {lrc_path}")
        else:
            try:
                lrc_content = lrc_path.read_text(encoding="utf-8")
                for line_no, line in enumerate(lrc_content.splitlines(), start=1):
                    ts = _parse_lrc_timestamp(line)
                    if ts is not None:
                        if cues and ts < cues[-1]:
                            errors.append(
                                f"Non-monotonic timestamp at line {line_no}: {ts:.3f}s < {cues[-1]:.3f}s"
                            )
                        cues.append(ts)
                if not cues:
                    errors.append("LRC file contains zero timed cues.")
                if args.duration is not None and cues and cues[-1] > args.duration:
                    errors.append(
                        f"Last cue ({cues[-1]:.3f}s) exceeds track duration ({args.duration:.3f}s)."
                    )
            except UnicodeDecodeError as exc:
                errors.append(f"LRC file is not valid UTF-8: {exc}")

    report = {
        "ok": len(errors) == 0,
        "txt_bytes": txt_bytes,
        "lrc_bytes": lrc_bytes,
        "cue_count": len(cues),
        "first_cue": cues[0] if cues else None,
        "last_cue": cues[-1] if cues else None,
        "errors": errors,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Helper CLI for song lyric transcription: resolve, separate, slice-slow, validate."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_res = sub.add_parser("resolve", help="Resolve NetEase Cloud Music metadata, lyric status, and optional download.")
    p_res.add_argument("--url", help="NetEase Cloud Music song URL.")
    p_res.add_argument("--id", help="Numeric NetEase song ID.")
    p_res.add_argument("--download-dir", help="Optional directory to download MP3 if missing.")
    p_res.set_defaults(func=cmd_resolve)

    p_sep = sub.add_parser("separate", help="Run Demucs vocal separation, RMS scan, and Pass-1 slicing.")
    p_sep.add_argument("--input", required=True, help="Source audio file path.")
    p_sep.add_argument("--out-dir", required=True, help="Output directory for vocal stem and Pass-1 slices.")
    p_sep.add_argument(
        "--checkpoint",
        default=os.environ.get("SONG_LYRICS_CHECKPOINT", ""),
        help="Optional path to a local Demucs safetensors checkpoint (defaults to $SONG_LYRICS_CHECKPOINT).",
    )
    p_sep.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help="HuggingFace Demucs model name when no local checkpoint is specified (default: htdemucs).",
    )
    p_sep.add_argument("--shifts", type=int, default=2, help="Demucs random shifts (default: 2).")
    p_sep.add_argument("--rms-thresh", type=float, default=0.006, help="1s RMS active vocal threshold (default: 0.006).")
    p_sep.add_argument("--merge-gap", type=float, default=6.0, help="Merge active gaps <= seconds (default: 6.0).")
    p_sep.add_argument("--slice-len", type=float, default=45.0, help="Pass-1 slice length in seconds (default: 45.0).")
    p_sep.add_argument("--overlap", type=float, default=2.0, help="Pass-1 slice overlap in seconds (default: 2.0).")
    p_sep.add_argument("--force", action="store_true", help="Re-run separation even if vocals WAV already exists.")
    p_sep.set_defaults(func=cmd_separate)

    p_sl = sub.add_parser("slice-slow", help="Cut slow-down proofread slices across Tracks A/B/C/orig.")
    p_sl.add_argument("--vocals", required=True, help="Path to separated *_vocals.wav.")
    p_sl.add_argument("--orig", help="Optional original audio path (required when track 'orig' is included).")
    p_sl.add_argument("--start", type=float, required=True, help="Start time in seconds.")
    p_sl.add_argument("--end", type=float, required=True, help="End time in seconds.")
    p_sl.add_argument("--name", required=True, help="Output filename prefix.")
    p_sl.add_argument("--out-dir", required=True, help="Output directory for slow-down clips.")
    p_sl.add_argument("--tracks", default="A,B", help="Comma-separated tracks from A,B,C,orig (default: A,B).")
    p_sl.add_argument("--tempo", type=float, help="Optional tempo override for all selected tracks (must be >= 0.50).")
    p_sl.set_defaults(func=cmd_slice_slow)

    p_val = sub.add_parser("validate", help="Validate UTF-8 lyrics TXT and monotonic LRC deliverables.")
    p_val.add_argument("--txt", required=True, help="Path to *_lyrics.txt.")
    p_val.add_argument("--lrc", required=True, help="Path to *_refined.lrc.")
    p_val.add_argument("--duration", type=float, help="Optional track duration in seconds.")
    p_val.set_defaults(func=cmd_validate)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
