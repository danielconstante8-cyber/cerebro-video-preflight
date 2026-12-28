#!/usr/bin/env python3
"""Inspect a local video before export/publication. No uploads or changes to media."""

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path


FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,mpeg,flv,ogg"
PROFILES = {"vertical": (1080, 1920), "horizontal": (1920, 1080), "square": (1080, 1080)}
NUMBER = r"[-+]?(?:\d+(?:\.\d+)?|inf|nan)"


def finite(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError):
        return None


def fraction(value):
    try:
        result = float(Fraction(str(value).replace(":", "/")))
        return result if math.isfinite(result) and result > 0 else None
    except (ValueError, ZeroDivisionError, OverflowError):
        return None


def positive_int(value):
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def finite_arg(value):
    number = finite(value)
    if number is None:
        raise argparse.ArgumentTypeError("expected a finite number")
    return number


def positive_float(value):
    number = finite_arg(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("expected a positive number")
    return number


def input_options():
    # Local regular-file inputs only. Exclude playlist and network protocols/demuxers.
    return ["-protocol_whitelist", "file,pipe", "-format_whitelist", FORMATS]


def run(command, timeout):
    return subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, check=False)


def probe(file, ffprobe, timeout):
    # Probe data is parsed locally; no tags, paths in metadata, or raw logs are returned.
    result = run([ffprobe, "-v", "error", *input_options(), "-show_streams", "-show_format",
                  "-of", "json", "-i", str(file)], timeout)
    if result.returncode:
        raise ValueError("FFprobe could not open or inspect this media (unsupported, damaged or inaccessible).")
    return json.loads(result.stdout)


def choose_stream(streams, kind, index=None):
    eligible = [s for s in streams if s.get("codec_type") == kind and not s.get("disposition", {}).get("attached_pic")]
    if index is not None:
        return next((s for s in eligible if s.get("index") == index), None)
    return next((s for s in eligible if s.get("disposition", {}).get("default")), eligible[0] if eligible else None)


def video_fields(stream):
    if stream is None:
        return None
    width, height = stream.get("width"), stream.get("height")
    sar = fraction(stream.get("sample_aspect_ratio")) or 1.0
    rotation = next((finite(s.get("rotation")) for s in stream.get("side_data_list", []) if finite(s.get("rotation")) is not None), None)
    if rotation is None:
        rotation = finite(stream.get("tags", {}).get("rotate")) or 0.0
    # Orientation metadata is commonly 0 / 90 / 180 / 270. For arbitrary angles do not pretend
    # to know the final bounding box. Square-pixel equivalent display sizes use sample aspect ratio.
    display_width, display_height = (width * sar, float(height)) if width and height else (None, None)
    right_angle = abs(rotation / 90 - round(rotation / 90)) < 0.001
    if display_width is not None and right_angle and round(rotation / 90) % 2:
        display_width, display_height = display_height, display_width
    if not right_angle:
        display_width = display_height = None
    ratio = display_width / display_height if display_width and display_height else None
    return {"index": stream.get("index"), "codec": stream.get("codec_name"), "pixel_format": stream.get("pix_fmt"),
            "width": width, "height": height, "sample_aspect_ratio": stream.get("sample_aspect_ratio"),
            "rotation_degrees": rotation, "display_width": round(display_width, 2) if display_width is not None else None,
            "display_height": round(display_height, 2) if display_height is not None else None,
            "display_aspect_ratio": round(ratio, 6) if ratio else None,
            "average_fps": fraction(stream.get("avg_frame_rate")), "nominal_fps": fraction(stream.get("r_frame_rate"))}


def audio_fields(stream):
    if stream is None:
        return None
    return {"index": stream.get("index"), "codec": stream.get("codec_name"),
            "channels": stream.get("channels"), "channel_layout": stream.get("channel_layout"),
            "sample_rate_hz": int(stream["sample_rate"]) if str(stream.get("sample_rate", "")).isdigit() else None}


def parse_audio_log(log):
    """Extract summary only. Logs are discarded; segment times are decoded audio times."""
    summary = log.rsplit("Summary:", 1)[-1]
    def extract(pattern, source):
        match = re.search(pattern, source, flags=re.I | re.M)
        return finite(match.group(1)) if match else None
    integrated = extract(r"^\s*I:\s*(" + NUMBER + r")\s+LUFS", summary)
    true_peak = extract(r"^\s*Peak:\s*(" + NUMBER + r")\s+dBFS", summary)
    # astats reports individual channels AND Overall; overall is the final block.
    overall = log.rsplit(" Overall", 1)[-1] if " Overall" in log else ""
    sample_peak = extract(r"Peak level dB:\s*(" + NUMBER + ")", overall)
    sample_count = extract(r"Number of samples:\s*(" + NUMBER + ")", overall)
    segments = []
    for end, length in re.findall(r"silence_end:\s*(" + NUMBER + r")\s*\|\s*silence_duration:\s*(" + NUMBER + ")", log, re.I):
        e, d = finite(end), finite(length)
        if e is not None and d is not None and d >= 0:
            segments.append({"start_seconds": round(e - d, 4), "end_seconds": round(e, 4), "duration_seconds": round(d, 4)})
    return {"integrated_lufs": integrated, "true_peak_dbtp": true_peak, "sample_peak_dbfs": sample_peak,
            "decoded_samples": int(sample_count) if sample_count is not None else None,
            "silence_segments": segments, "silence_total_seconds": round(sum(x["duration_seconds"] for x in segments), 4)}


def scan_audio(file, stream_index, ffmpeg, args):
    # One decode pass. The ebur128 filter emits an integrated BS.1770-style estimate;
    # astats is used for decoded sample peak. Neither is proof of historical clipping.
    filters = ("ebur128=peak=true:framelog=verbose,"
               f"silencedetect=noise={args.silence_db}dB:d={args.silence_sec},"
               "astats=metadata=0:reset=0")
    result = run([ffmpeg, "-hide_banner", "-nostdin", "-nostats", "-loglevel", "info", "-xerror",
                  *input_options(), "-i", str(file), "-map", f"0:{stream_index}", "-vn", "-sn", "-dn",
                  "-af", filters, "-f", "null", "-"], args.timeout)
    if result.returncode:
        raise ValueError("FFmpeg audio analysis failed. Check installation/filter support and media integrity.")
    metrics = parse_audio_log(result.stderr)
    if metrics["decoded_samples"] is None or metrics["decoded_samples"] == 0:
        raise ValueError("FFmpeg did not report decoded audio samples; metrics are incomplete.")
    return metrics


def inspect(path, args, ffprobe, ffmpeg):
    report = {"file": str(path), "format": None, "video": None, "audio": None,
              "audio_analysis": {"status": "not_run"}, "video_decode": "not_requested", "issues": []}
    def issue(severity, code, message):
        report["issues"].append({"severity": severity, "code": code, "message": message})
    try:
        file = Path(path).expanduser().resolve(strict=True)
        if not file.is_file():
            raise ValueError("Input must be a regular local file, not a directory/device/URL.")
        raw = probe(file, ffprobe, args.timeout)
    except subprocess.TimeoutExpired:
        issue("error", "PROBE_TIMEOUT", "FFprobe exceeded the timeout; inspection is incomplete.")
        return report
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        issue("error", "INPUT_ERROR", str(exc))
        return report

    container = raw.get("format", {})
    duration = finite(container.get("duration"))
    report["format"] = {"name": container.get("format_name"), "duration_seconds": duration,
                        "size_bytes": file.stat().st_size, "bit_rate_bps": finite(container.get("bit_rate"))}
    streams = raw.get("streams", [])
    video = choose_stream(streams, "video", args.video_stream)
    audio = choose_stream(streams, "audio", args.audio_stream)
    vf, af = video_fields(video), audio_fields(audio)
    report["video"], report["audio"] = vf, af
    if not duration or duration <= 0:
        issue("warning", "UNKNOWN_DURATION", "Container did not expose a positive duration.")
    elif args.max_duration_sec is not None and duration > args.max_duration_sec:
        issue("warning", "DURATION_OVER_TARGET", f"Duration {duration:.2f}s exceeds your target of {args.max_duration_sec:g}s.")
    if vf is None:
        issue("error", "NO_VIDEO_STREAM", "No eligible video stream (or requested stream not found).")
    else:
        if vf["display_aspect_ratio"] is None:
            issue("warning", "UNKNOWN_DISPLAY_ASPECT", "Display aspect could not be determined (missing dimensions or arbitrary rotation).")
        elif args.profile in PROFILES:
            w, h = PROFILES[args.profile]
            ratio = vf["display_aspect_ratio"]
            if abs(ratio / (w / h) - 1) > 0.03:
                issue("warning", "ASPECT_MISMATCH", f"Display aspect {ratio:.4f} differs from {args.profile} reference {w}:{h}.")
            if vf["display_width"] < w or vf["display_height"] < h:
                issue("warning", "RESOLUTION_BELOW_REFERENCE", f"Display dimensions are below the {w}×{h} delivery reference in at least one axis.")
        if not vf["average_fps"]:
            issue("warning", "UNKNOWN_FRAME_RATE", "Average frame rate unavailable; verify playback or decode if needed.")
        if args.compatibility:
            if vf["codec"] != "h264":
                issue("warning", "VIDEO_CODEC_REFERENCE", "H.264 is a broadly compatible delivery reference; other codecs can be valid.")
            if vf["pixel_format"] != "yuv420p":
                issue("warning", "PIXEL_FORMAT_REFERENCE", "yuv420p is a widely compatible SDR delivery reference; HDR/other formats can be intentional.")
        if args.decode_video:
            if not ffmpeg:
                issue("error", "FFMPEG_MISSING", "Video decode requested but FFmpeg was not found.")
                report["video_decode"] = "failed"
            else:
                try:
                    result = run([ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-xerror", "-err_detect", "explode",
                                  *input_options(), "-i", str(file), "-map", f"0:{vf['index']}", "-an", "-sn", "-dn", "-f", "null", "-"], args.timeout)
                    report["video_decode"] = "passed" if result.returncode == 0 else "failed"
                    if result.returncode:
                        issue("error", "VIDEO_DECODE_FAILED", "FFmpeg reported a video decoding error.")
                except subprocess.TimeoutExpired:
                    report["video_decode"] = "timeout"
                    issue("error", "VIDEO_DECODE_TIMEOUT", "Video decoding exceeded the supplied timeout.")
    if args.compatibility and ("mp4" not in str(container.get("format_name", "")).split(",") or file.suffix.lower() != ".mp4"):
        issue("warning", "CONTAINER_REFERENCE", "MP4 is a common delivery reference; this input does not have both an MP4 extension and compatible demuxer family. Other containers may be valid.")
    if args.compatibility and af and af["codec"] != "aac":
        issue("warning", "AUDIO_CODEC_REFERENCE", "AAC is a common MP4 delivery reference; other audio codecs may be valid.")

    if af is None:
        report["audio_analysis"]["status"] = "no_audio"
        issue("error" if args.audio_stream is not None else "warning", "NO_AUDIO_STREAM", "No eligible audio stream (or requested stream not found). Silent videos may be intentional.")
    elif args.no_audio_scan:
        report["audio_analysis"]["status"] = "skipped"
    elif not ffmpeg:
        report["audio_analysis"]["status"] = "failed"
        issue("error", "FFMPEG_MISSING", "Audio scan could not run: FFmpeg was not found. Use --no-audio-scan for metadata-only inspection.")
    else:
        try:
            metrics = scan_audio(file, af["index"], ffmpeg, args)
            report["audio_analysis"] = {"status": "complete", **metrics}
            loudness = metrics["integrated_lufs"]
            if loudness is None:
                issue("warning", "LOUDNESS_UNAVAILABLE", "No finite integrated loudness reported (silence or unavailable data).")
            elif loudness < args.min_lufs:
                issue("warning", "LOUDNESS_LOW", f"Integrated loudness {loudness:g} LUFS is below the chosen review range.")
            elif loudness > args.max_lufs:
                issue("warning", "LOUDNESS_HIGH", f"Integrated loudness {loudness:g} LUFS is above the chosen review range.")
            peak = metrics["true_peak_dbtp"]
            if peak is not None and peak >= args.true_peak_warn:
                issue("warning", "TRUE_PEAK_NEAR_LIMIT", f"Estimated true peak {peak:g} dBTP meets/exceeds your review threshold {args.true_peak_warn:g} dBTP.")
            decoded_peak = metrics["sample_peak_dbfs"]
            if decoded_peak is not None and decoded_peak >= -0.1:
                issue("warning", "POSSIBLE_CLIPPING", f"Decoded sample peak {decoded_peak:.3f} dBFS is near/above full scale. Potential clipping/headroom risk; not proof of audible distortion.")
            if metrics["silence_segments"]:
                issue("warning", "SILENCE_DETECTED", f"Found {len(metrics['silence_segments'])} quiet segment(s) totaling {metrics['silence_total_seconds']:.2f}s. Listen to check whether gaps are intentional.")
        except subprocess.TimeoutExpired:
            report["audio_analysis"]["status"] = "timeout"
            issue("error", "AUDIO_SCAN_TIMEOUT", "Audio scan exceeded the supplied timeout; inspection is incomplete.")
        except (ValueError, OSError) as exc:
            report["audio_analysis"]["status"] = "failed"
            issue("error", "AUDIO_SCAN_FAILED", str(exc))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Local preflight for video files with FFprobe/FFmpeg; does not modify media.")
    parser.add_argument("files", nargs="+", help="one or more authorized local video files")
    parser.add_argument("--profile", choices=("any", *PROFILES), default="vertical", help="delivery framing reference (default vertical)")
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    parser.add_argument("--strict-warnings", action="store_true", help="return exit 2 for warnings without errors")
    parser.add_argument("--no-audio-scan", action="store_true", help="metadata only for audio")
    parser.add_argument("--decode-video", action="store_true", help="decode full video stream to detect technical errors (slower)")
    parser.add_argument("--compatibility", action="store_true", help="warn against common MP4/H.264/AAC/yuv420p delivery references")
    parser.add_argument("--video-stream", type=int, help="global FFprobe video stream index; default selects disposition/default or first")
    parser.add_argument("--audio-stream", type=int, help="global FFprobe audio stream index; default selects disposition/default or first")
    parser.add_argument("--timeout", type=positive_int, default=180, help="seconds per FFprobe/FFmpeg process")
    parser.add_argument("--max-duration-sec", type=positive_float)
    parser.add_argument("--min-lufs", type=finite_arg, default=-24.0)
    parser.add_argument("--max-lufs", type=finite_arg, default=-10.0)
    parser.add_argument("--true-peak-warn", type=finite_arg, default=-1.0)
    parser.add_argument("--silence-db", type=finite_arg, default=-45.0)
    parser.add_argument("--silence-sec", type=positive_float, default=0.7)
    args = parser.parse_args(argv)
    if args.min_lufs > args.max_lufs or args.silence_db >= 0:
        parser.error("min LUFS cannot exceed max LUFS; silence dB must be negative")
    if any(i is not None and i < 0 for i in (args.video_stream, args.audio_stream)):
        parser.error("stream indices must be nonnegative")
    ffprobe, ffmpeg = shutil.which("ffprobe"), shutil.which("ffmpeg")
    if not ffprobe:
        print("FFprobe is required but was not found in PATH. Install FFmpeg/FFprobe first.", file=sys.stderr)
        return 1
    reports = [inspect(path, args, ffprobe, ffmpeg) for path in args.files]
    errors = sum(i["severity"] == "error" for r in reports for i in r["issues"])
    warnings = sum(i["severity"] == "warning" for r in reports for i in r["issues"])
    config = {k: v for k, v in vars(args).items() if k not in ("files", "json", "strict_warnings")}
    if args.json:
        print(json.dumps({"config": config, "errors": errors, "warnings": warnings, "reports": reports}, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        for report in reports:
            print(f"\n{report['file']}")
            fmt, v, a = report["format"], report["video"], report["audio"]
            if fmt:
                print(f"  Container: {fmt['name']} | Duration: {fmt['duration_seconds']} s | Bytes: {fmt['size_bytes']}")
            if v:
                print(f"  Video #{v['index']}: {v['codec']} {v['width']}x{v['height']} ({v['rotation_degrees']}° rotation), display {v['display_width']}x{v['display_height']}, avg fps {v['average_fps']}")
            if a:
                print(f"  Audio #{a['index']}: {a['codec']}, {a['channels']} channels, {a['sample_rate_hz']} Hz")
            m = report["audio_analysis"]
            print(f"  Audio analysis: {m['status']}; video decode: {report['video_decode']}")
            if m["status"] == "complete":
                print(f"  Loudness: {m['integrated_lufs']} LUFS | true peak: {m['true_peak_dbtp']} dBTP | sample peak: {m['sample_peak_dbfs']} dBFS")
                for segment in m["silence_segments"]:
                    print(f"  Quiet audio {segment['start_seconds']:.3f}s–{segment['end_seconds']:.3f}s ({segment['duration_seconds']:.3f}s)")
            for item in report["issues"]:
                print(f"  {item['severity'].upper()} {item['code']}: {item['message']}")
        print(f"\nSummary: {errors} errors, {warnings} warnings. Warnings require editorial judgment.")
    return 1 if errors else (2 if warnings and args.strict_warnings else 0)


if __name__ == "__main__":
    sys.exit(main())
