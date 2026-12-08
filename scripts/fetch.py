"""Get a song and its metadata into a work folder: audio.wav (44.1 kHz stereo), meta.json, cover.jpg.

Usage: python -I fetch.py <url or file> <workdir> [--cookies-from-browser firefox|chrome|edge|safari|brave]

Links (YouTube, YouTube Music, SoundCloud, TikTok and the rest yt-dlp supports) download with yt-dlp:
free, no account, no key. Only the audio is kept. A local file (mp3, wav, flac, m4a, or a video) is
converted as is. meta.json carries title, artist/channel, date, views, likes and the description.
Some sites refuse without a signed-in session: then pass --cookies-from-browser (yt-dlp reads that
browser's cookies on this computer), or download the song yourself and pass the file."""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import log, probe, run, save  # noqa: E402

AUDIO_EXT = (".m4a", ".webm", ".opus", ".mp3", ".ogg", ".wav", ".flac", ".aac", ".mp4", ".mkv", ".mov")


def platform_of(url):
    u = url.lower()
    for name, keys in (("youtube", ("youtube.com", "youtu.be")), ("soundcloud", ("soundcloud.com",)),
                       ("tiktok", ("tiktok.com",)), ("instagram", ("instagram.com",)),
                       ("zingmp3", ("zingmp3.vn",)), ("nhaccuatui", ("nhaccuatui.com",))):
        if any(k in u for k in keys):
            return name
    return "web"


def ytdlp(url, wd, cookies_from=None):
    cmd = [sys.executable, "-m", "yt_dlp", "--no-playlist", "--no-warnings", "-q"]
    if shutil.which("node"):  # YouTube's player needs a JS runtime; yt-dlp also finds deno on its own
        cmd += ["--js-runtimes", "node"]
    if cookies_from:
        cmd += ["--cookies-from-browser", cookies_from]
    cmd += ["-f", "ba/b", "--write-info-json", "--write-thumbnail", "--convert-thumbnails", "jpg",
            "-o", str(wd / "source.%(ext)s"), url]
    r = run(cmd, timeout=1800)
    cands = [p for p in wd.glob("source.*") if p.suffix.lower() in AUDIO_EXT]
    if not cands:
        return None, None, (r.stderr or r.stdout or "").strip()[-600:]
    info = {}
    ij = wd / "source.info.json"
    if ij.exists():
        info = json.load(open(ij, encoding="utf-8"))
        ij.unlink()  # megabytes of format lists; meta.json keeps what matters
    thumb = wd / "source.jpg"
    if thumb.exists():
        shutil.move(str(thumb), str(wd / "cover.jpg"))
    return info, cands[0], None


def norm_meta(info, src, plat):
    keep = {}
    for k in ("id", "title", "track", "artist", "album", "release_year", "description", "channel", "uploader",
              "channel_follower_count", "upload_date", "duration", "view_count", "like_count", "comment_count",
              "webpage_url", "tags", "categories", "chapters"):
        if info.get(k) is not None:
            keep[k] = info[k]
    if keep.get("description") and len(keep["description"]) > 4000:
        keep["description"] = keep["description"][:4000] + " ..."
    keep["source"] = src
    keep["platform"] = plat
    return keep


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("src")
    ap.add_argument("workdir")
    ap.add_argument("--cookies-from-browser", dest="cookies", default=None)
    a = ap.parse_args()
    src, wd = a.src, Path(a.workdir)
    wd.mkdir(parents=True, exist_ok=True)
    wav = wd / "audio.wav"
    if wav.exists() and (wd / "meta.json").exists():
        log("already fetched:", wav)
        return
    if os.path.exists(src):
        p = Path(src).resolve()
        raw = p
        meta = {"source": str(p), "platform": "file", "title": p.stem}
    else:
        plat = platform_of(src)
        info, raw, err = ytdlp(src, wd, a.cookies)
        if info is None:
            raise SystemExit(f"download failed: {err}\nIf the site wants a signed-in session, re-run with "
                             "--cookies-from-browser <browser you're signed in on>, or download the song "
                             "yourself and pass the file instead of the link.")
        meta = norm_meta(info, src, plat)
    r = run(["ffmpeg", "-y", "-v", "error", "-i", raw, "-vn", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", wav])
    if r.returncode or not wav.exists():
        raise SystemExit(f"could not decode {raw}: {r.stderr.strip()[-300:]}")
    meta["source_audio"] = probe(raw)
    meta["probe"] = probe(wav)
    if raw.parent == wd and raw != wav:
        raw.unlink()  # the wav is what every later step reads
    save(wd / "meta.json", meta)
    pr = meta["probe"]
    log(f"fetched {meta.get('platform')}: {pr['duration']:.1f}s"
        f" | {meta.get('artist') or meta.get('channel') or meta.get('uploader') or ''}"
        f" | {(meta.get('track') or meta.get('title') or '')[:70]} | views {meta.get('view_count')}")
    if meta["source_audio"].get("bitrate_kbps") and meta["source_audio"]["bitrate_kbps"] < 100 \
            and meta["source_audio"].get("codec") in ("mp3", "aac"):
        log("note: low-bitrate source; the mix measurements above ~15 kHz are the codec's, not the song's")


if __name__ == "__main__":
    main()
