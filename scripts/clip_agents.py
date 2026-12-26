"""Independent handoffs for growth analysis, mining, transcription and replay matching."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
from statistics import median
from urllib.parse import parse_qs, urlsplit


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def public_link(url):
    """Accept only platform-native short-form surfaces, never generic YouTube watch URLs or IG posts."""
    link = urlsplit(url)
    if link.scheme != "https" or link.username or link.password or link.port:
        return None
    host, path = link.hostname, link.path
    if host in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
        match = re.fullmatch(r"/shorts/([A-Za-z0-9_-]{11})/?", path)
        if match:
            video = match[1]
            return "youtube", video, "https://www.youtube.com/shorts/" + video
    if host in {"instagram.com", "www.instagram.com"}:
        match = re.fullmatch(r"/reel/([A-Za-z0-9_-]+)/?", path)
        if match:
            video = match[1]
            return "instagram", video, "https://www.instagram.com/reel/" + video + "/"
    if host in {"tiktok.com", "www.tiktok.com"}:
        match = re.fullmatch(r"/(@[A-Za-z0-9_.-]+)/video/([0-9]+)/?", path)
        if match:
            return "tiktok", match[2], f"https://www.tiktok.com/{match[1]}/video/{match[2]}"
    return None


def duration_seconds(item):
    value = item.get("duration")
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
        return round(float(value), 3)
    metadata = item.get("metadata")
    value = metadata.get("duration") if isinstance(metadata, dict) else None
    if isinstance(value, str):
        match = re.fullmatch(r"PT(?:(\\d+(?:\\.\\d+)?)H)?(?:(\\d+(?:\\.\\d+)?)M)?(?:(\\d+(?:\\.\\d+)?)S)?", value)
        if match and any(part is not None for part in match.groups()):
            hours, minutes, seconds = (float(part or 0) for part in match.groups())
            return round(hours * 3600 + minutes * 60 + seconds, 3)
    return None


def short_format(platform):
    return {"youtube": "youtube_short", "instagram": "instagram_reel", "tiktok": "tiktok_video"}[platform]

def mine(items, now, min_views=1000, min_per_hour=100):
    leads = {}
    for item in items:
        try:
            link = public_link(item["url"])
            age = now - datetime.fromisoformat(item["publishedAt"].replace("Z", "+00:00"))
            metrics = {key: item.get(key) for key in ("views", "likes", "shares")}
            if any(value is not None and (type(value) is not int or value < 0) for value in metrics.values()):
                continue
            views = metrics["views"]
            if not link or views is None or views < min_views or not timedelta(0) <= age <= timedelta(days=7):
                continue
        except (KeyError, ValueError, TypeError):
            continue
        platform, video, url = link
        velocity = (views + 4 * (metrics["likes"] or 0) + 8 * (metrics["shares"] or 0)) / max(2, age.total_seconds()/3600)
        if velocity < min_per_hour:
            continue
        record = {"platform": platform, "format": short_format(platform), "id": video, "url": url,
                  "publishedAt": item["publishedAt"], "durationSeconds": duration_seconds(item),
                  "channel": item.get("channel"), "title": item.get("title"), **metrics,
                  "weightedEngagementPerHour": round(velocity, 2)}
        key = (platform, video)
        if key not in leads or velocity > leads[key]["weightedEngagementPerHour"]:
            leads[key] = record
    return sorted(leads.values(), key=lambda item: -item["weightedEngagementPerHour"])


def growth_report(rows, now):
    signals = mine(rows, now, min_views=1, min_per_hour=0)
    metadata = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            link = public_link(row.get("url", ""))
        except (ValueError, TypeError, AttributeError):
            continue
        if link:
            metadata[link[2]] = row

    platforms = {}
    for platform in ("youtube", "instagram", "tiktok"):
        pool = [signal for signal in signals if signal["platform"] == platform and signal["channel"]]
        sorted_pool = sorted(pool, key=lambda signal: -signal["views"])
        channels = {signal["channel"] for signal in pool}
        references = []
        selected_channels = set()
        for signal in sorted_pool:
            if signal["channel"] in selected_channels:
                continue
            selected_channels.add(signal["channel"])
            source_row = metadata[signal["url"]]
            peers = [peer["views"] for peer in pool if peer["channel"] == signal["channel"] and peer != signal]
            references.append({
                **signal,
                "metadata": source_row.get("metadata"),
                "commentCount": source_row.get("commentCount"),
                "commentSample": source_row.get("commentSample"),
                "otherVideosInSample": len(peers),
                "medianViewsOfOtherVideosInSample": median(peers) if peers else None,
            })
            if len(references) == 8:
                break
        platforms[platform] = {
            "coverage": "sampled" if pool else "no_verified_sample",
            "videosInSample": len(pool),
            "channelsInSample": len(channels),
            "references": references,
        }

    return {"sampledAt": now.isoformat(), "windowDays": 7, "platforms": platforms}


def transcribe(leads, media, out):
    import subprocess
    import numpy as np
    from faster_whisper import WhisperModel

    model = None
    receipts = []
    out.mkdir(parents=True, exist_ok=True)
    for lead in leads:
        key = lead["platform"] + "-" + lead["id"]
        paths = [p for p in media.glob(key + ".*") if p.suffix.lower() in {".mp4", ".m4a", ".mp3", ".wav", ".webm", ".opus", ".mov", ".ogg"}]
        if len(paths) != 1:
            receipts.append({"key": key, "status": "authorized_media_missing_or_ambiguous"})
            continue
        path = paths[0]
        try:
            probe = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                "format=duration,format_name:stream=codec_type,codec_name,width,height", "-of", "json", str(path)], timeout=30))
            raw = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
                "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], timeout=90)
            if not raw:
                raise ValueError("Empty audio")
            if model is None:
                model = WhisperModel("small", device="cpu", compute_type="int8")
            samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
            segments, info = model.transcribe(samples, vad_filter=True)
            rows = [{"start": s.start, "end": s.end, "text": s.text.strip()} for s in segments]
            write(out / (key + ".json"), {"metadata": lead, "media": probe, "language": info.language, "transcript": rows})
            receipts.append({"key": key, "status": "transcribed" if rows else "no_speech"})
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            receipts.append({"key": key, "status": "transcription_failed", "reason": type(exc).__name__})
    return receipts


def locate(corpus, directory):
    from match_live_transcripts import match

    results = []
    for path in sorted(directory.glob("*.json")):
        record = read(path)
        lead = record["metadata"]
        result = match(corpus, record["transcript"])
        if result["status"] == "candidate_for_media_review":
            hit = result["match"]
            start = math.floor(hit["start"])
            duration = min(45, max(30, math.ceil(float(record["media"]["format"]["duration"]))))
            results.append({"reference": lead["url"], "status": "awaiting_editorial_review",
                            "day": hit["day"], "source": hit["url"], "start": start,
                            "end": start + duration, "agreement": hit["agreement"]})
        else:
            results.append({"reference": lead["url"], **result})
    return results


def render(results, out):
    from scan_coringa_archive import ARCHIVE
    from produce_candidate import produce

    for row in [entry for entry in results if entry["status"] == "awaiting_editorial_review"][:2]:
        original = ARCHIVE.get(row["day"])
        if not original:
            continue
        video, day, length = original
        url = "https://kick.com/coringa/videos/" + video
        start, end = row["start"], row["end"]
        if row["source"] != url or not 0 <= start < end <= length:
            continue
        candidate = {"id": f"kick-clip-coringa-vod-{video}-{start}", "source": "Kick",
                     "channel": "LOUD Coringa", "channelSlug": "coringa", "url": url,
                     "publishedAt": day + "T00:00:00Z", "language": "pt-BR",
                     "score": round(row["agreement"] * 100), "start": start, "duration": end - start,
                     "title": "Momento da live de LOUD Coringa", "discovery": "third-party-clip",
                     "referenceClip": {"url": row["reference"]}, "evidence": "Transcript alignment; media review required"}
        folder = out / f"corte-{start}"
        try:
            produce(candidate, folder)
        except Exception as exc:
            row["render"] = type(exc).__name__
        else:
            row["render"] = "ready_for_media_review"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("mine", "transcribe", "locate", "render"))
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--media", type=Path)
    parser.add_argument("--corpus", type=Path)
    args = parser.parse_args()
    if args.stage == "mine":
        report = read(args.input)
        rows = report if isinstance(report, list) else report["metricSignals"]
        now = datetime.now(timezone.utc)
        write(args.output.with_name("growth.json"), growth_report(rows, now))
        write(args.output, mine(rows, now))
    elif args.stage == "transcribe":
        if args.media is None:
            parser.error("transcribe requires --media")
        write(args.output, transcribe(read(args.input), args.media, args.output.parent / "transcripts"))
    elif args.stage == "render":
        results = read(args.input)
        render(results, args.output.parent)
        write(args.output, results)
    else:
        if args.corpus is None:
            parser.error("locate requires --corpus")
        write(args.output, locate(read(args.corpus), args.input))


if __name__ == "__main__":
    main()
