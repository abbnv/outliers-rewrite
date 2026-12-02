#!/usr/bin/env python3
"""
Выгружает метаданные и чистый текст субтитров YouTube-ролика (аутлайера) через yt-dlp.

Использование:
  python3 fetch_outlier.py "<YOUTUBE_URL>" "<OUTPUT_DIR>"
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


def clean_vtt(vtt_text: str) -> str:
    """Очищает WebVTT субтитры от таймкодов, тегов и дублирующихся строк."""
    lines = []
    for raw_line in vtt_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            continue
        if "-->" in line:
            continue
        line = re.sub(r"<[^>]+>", "", line)
        line = re.sub(r"&nbsp;", " ", line)
        line = re.sub(r"&amp;", "&", line)
        line = re.sub(r"&quot;", '"', line)
        line = re.sub(r"&#39;", "'", line)
        line = re.sub(r"\s+", " ", line).strip()
        if not line:
            continue
        if lines and lines[-1] == line:
            continue
        if lines and line.startswith(lines[-1]):
            lines[-1] = line
            continue
        lines.append(line)
    return "\n".join(lines)


def main():
    if len(sys.argv) < 3:
        print("Usage: fetch_outlier.py <youtube_url> <output_dir>", file=sys.stderr)
        sys.exit(1)

    if not shutil.which("yt-dlp"):
        print(
            "Error: yt-dlp is not installed. Install it via `brew install yt-dlp` or `pip install yt-dlp`.",
            file=sys.stderr,
        )
        sys.exit(1)

    url = sys.argv[1]
    out_dir = Path(sys.argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Получаем метаданные JSON (с фоллбэком на cookies из Chrome при ограничениях YouTube)
    meta_cmd = ["yt-dlp", "--dump-single-json", "--no-warnings", url]
    meta_proc = subprocess.run(meta_cmd, capture_output=True, text=True)
    if meta_proc.returncode != 0:
        meta_cmd_cookies = [
            "yt-dlp",
            "--cookies-from-browser",
            "chrome",
            "--dump-single-json",
            "--no-warnings",
            url,
        ]
        meta_proc = subprocess.run(meta_cmd_cookies, capture_output=True, text=True)
        if meta_proc.returncode != 0:
            print(f"Error fetching metadata: {meta_proc.stderr}", file=sys.stderr)
            sys.exit(1)

    meta = json.loads(meta_proc.stdout)
    summary = {
        "id": meta.get("id"),
        "title": meta.get("title"),
        "channel": meta.get("channel") or meta.get("uploader"),
        "upload_date": meta.get("upload_date"),
        "duration_sec": meta.get("duration"),
        "view_count": meta.get("view_count"),
        "like_count": meta.get("like_count"),
        "channel_follower_count": meta.get("channel_follower_count"),
        "thumbnail": meta.get("thumbnail"),
        "webpage_url": meta.get("webpage_url"),
        "chapters": meta.get("chapters") or [],
        "description": meta.get("description", ""),
    }

    (out_dir / "metadata.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 2. Скачиваем субтитры (сначала ручные, затем авто; фоллбэк на --cookies-from-browser chrome при 429)
    base_sub_args = [
        "--skip-download",
        "--write-subs",
        "--write-auto-subs",
        "--sub-langs",
        "en,ru",
        "--sub-format",
        "vtt",
        "-o",
        str(out_dir / "subs.%(ext)s"),
        "--no-warnings",
        url,
    ]
    subprocess.run(["yt-dlp", *base_sub_args], capture_output=True, text=True)
    if not list(out_dir.glob("subs.*.vtt")):
        subprocess.run(
            ["yt-dlp", "--cookies-from-browser", "chrome", *base_sub_args],
            capture_output=True,
            text=True,
        )

    vtt_files = sorted(out_dir.glob("subs.*.vtt"))
    transcript_text = ""
    chosen_sub = None
    if vtt_files:
        chosen_sub = vtt_files[0]
        raw_vtt = chosen_sub.read_text(encoding="utf-8", errors="ignore")
        transcript_text = clean_vtt(raw_vtt)
        (out_dir / "transcript.txt").write_text(transcript_text, encoding="utf-8")

    print(
        json.dumps(
            {
                "status": "ok",
                "title": summary["title"],
                "channel": summary["channel"],
                "upload_date": summary["upload_date"],
                "duration_sec": summary["duration_sec"],
                "view_count": summary["view_count"],
                "channel_follower_count": summary["channel_follower_count"],
                "chapters_count": len(summary["chapters"]),
                "transcript_file": str(out_dir / "transcript.txt") if chosen_sub else None,
                "transcript_chars": len(transcript_text),
                "metadata_file": str(out_dir / "metadata.json"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
