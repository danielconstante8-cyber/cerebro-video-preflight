# Cerebro Video Preflight

**Local video quality checks before upload.** Catch technically malformed media, unexpected framing and audio issues before they reach a publishing queue. Inspect your own videos without uploading, transcoding or changing the original. Designed for independent creators and editing agents.

[Español](README.es.md) · [Agent skill](SKILL.md) · [MIT license](LICENSE)

## Quick start

- Python 3.10+ (standard library only; no pip packages).
- FFmpeg and FFprobe on `PATH`. Use a trusted installation for your platform: [FFmpeg downloads](https://ffmpeg.org/download.html). If using metadata only, FFprobe alone is enough.
- From this folder:

```sh
python3 scripts/video_preflight.py my-video.mp4
python3 scripts/video_preflight.py my-video.mp4 --profile vertical --decode-video --compatibility
python3 scripts/video_preflight.py my-video.mp4 --json > report.json
python3 scripts/video_preflight.py first.mp4 second.mp4 --profile any --no-audio-scan
```

On Windows replace `python3` with `py -3` if needed. Quote paths containing spaces. The default is the vertical profile for creators of short-form video. On long or high-resolution media, decoding may take time; the default process timeout is 180 seconds. Increase `--timeout` if appropriate.

## What it checks

| Area | Measurement or check |
| --- | --- |
| Container | FFprobe format family, byte size, duration and declared average bit rate when present |
| Video | Selected video stream, codec, pixel format, raw and square-pixel equivalent dimensions, rotation metadata, aspect ratio, average and nominal frame rate |
| Delivery | Optional vertical 1080×1920, horizontal 1920×1080 or square 1080×1080 references; framing and size mismatches are warnings only |
| Audio | Selected stream, codec, channels and sampling rate; FFmpeg integrated loudness (LUFS), estimated true peak (dBTP), decoded sample peak (dBFS) |
| Quiet sections | Time spans and duration using FFmpeg `silencedetect`; a quiet segment may be deliberate, not an editing mistake |
| Clipping risk | Samples within 0.1 dB of full scale or over it trigger a warning; this does **not** prove clipping or audible distortion |
| Decoding | `--decode-video` decodes the selected full video stream to a null output, reporting FFmpeg errors; audio scan decodes the selected audio stream by default |
| Compatibility | `--compatibility` compares to common SDR MP4/H.264/AAC/yuv420p delivery choices; other codecs, formats, HDR and pixel formats may be entirely valid |

Default audio review references: -24 to -10 LUFS integrated loudness, true-peak warning at -1 dBTP, silence below -45 dB for at least 0.7 s. They are **configurable editorial starting points**, not mandatory platform rules, recommendations for every genre, safe loudness targets or proof of monetization eligibility. True peak is the FFmpeg filter's estimate; FFmpeg may report nonfinite values or a low gated loudness for silent audio. Null values are missing/nonfinite measurements, not measured zeros.

```sh
python3 scripts/video_preflight.py my-video.mp4 --max-duration-sec 90 \
  --min-lufs -23 --max-lufs -12 --true-peak-warn -1 \
  --silence-db -42 --silence-sec 1 --timeout 600
```

Select a global stream index with `--video-stream 0` or `--audio-stream 1` if a container has multiple tracks; otherwise the disposition-default stream or first eligible stream is selected. Attached cover artwork is not treated as video. Process files separately if their stream indices differ. `--profile any` disables framing/size-reference checks. `--no-audio-scan` skips decoding and loudness analysis, even if audio metadata is present. Inspect the `status` fields before treating the report as complete.

## Results

The terminal output is readable; `--json` returns a configuration, counts and reports with stable diagnostic codes, local file path, technical metadata and quiet time spans. It intentionally omits title/author tags and raw FFmpeg logs. Exit code 0 means no error, but warnings may remain; 1 means input/probe/decode/analysis error; 2 means warnings without errors if `--strict-warnings` is supplied. The command-line parser also returns 2 for invalid arguments.

**Example:** `POSSIBLE_CLIPPING` and `SILENCE_DETECTED` are warnings, not reasons to auto-trim or normalize. Listen around the reported quiet sections, review the waveform and final mix, and only modify a separate copy if necessary.

## Synthetic demonstration

This generates an original three-second color pattern and isolated test tone with a quiet interval. No downloaded footage or music is involved; the low resolution is intentional to exercise the warning system.

```sh
ffmpeg -hide_banner -nostdin -f lavfi -i "testsrc2=size=180x320:rate=25:duration=3" \
  -f lavfi -i "sine=frequency=1000:sample_rate=48000:duration=3,volume=0:enable='between(t,1,2)'" \
  -c:v mpeg4 -q:v 5 -c:a aac -shortest demo.mp4
python3 scripts/video_preflight.py demo.mp4 --decode-video --json
```

Expect low-resolution and quiet-interval warnings and a passing decode on a supported FFmpeg build. Exact measured values vary by codec and version. If a test file already exists FFmpeg will prompt or refuse to overwrite; choose a new name. The repository contains no binary fixtures.

## Privacy and boundaries

The script accepts regular local files only, invokes FFmpeg/FFprobe without a shell, restricts input protocols to local file/pipe and common video demuxers, and writes no media output. No telemetry, accounts, cloud calls or network features are implemented. Never open untrusted media on an obsolete FFmpeg build; the whitelist is not a sandbox. Files with unusually large content can use substantial CPU/memory. Reports include local paths: redact if sharing.

This tool cannot judge visual framing of faces/text, story quality, factual claims, copyright, speech errors, mispronunciations, duplicate takes, subtitle alignment, or whether YouTube/TikTok will accept or monetize the video. It cannot certify constant frame rate just by comparing reported rates; full decode still does not establish actual audio-video sync. Silence within the decoded selected audio excludes silence not present in that stream (e.g., timestamp gaps or a separate track). True peak/silence are estimates that depend on the FFmpeg filters. It is not a replacement for watching and listening through the final export.

For subtitle checks, use a separate SRT/VTT QA pass or the [Cerebro Híbrido subtitle editor](https://cerebrohibrido.com/utilidades/editor-de-subtitulos-srt-vtt/). For encoding estimates, see the [bitrate/file-size calculator](https://cerebrohibrido.com/utilidades/calculadora-de-bitrate-y-peso-de-video/). This repository does not bundle either tool.

## Tests and agent integration

```sh
python3 -m unittest discover -s tests -v
```

The tests generate temporary synthetic media using FFmpeg, invoke the actual CLI, verify expected warning/error behavior, and confirm the source's SHA-256 is unchanged. If FFmpeg/FFprobe are absent, integration tests skip and parser/geometry tests still run. Tested in Linux with Python 3.12 and FFmpeg/FFprobe 7.1.6; Windows/macOS not directly tested.

The [SKILL.md](SKILL.md) describes portable agent use. It does not install anything or grant permission to upload, modify or publish a video.

Technical references: [FFprobe](https://ffmpeg.org/ffprobe.html), [FFmpeg ebur128](https://ffmpeg.org/ffmpeg-filters.html#ebur128), [silencedetect](https://ffmpeg.org/ffmpeg-filters.html#silencedetect), [astats](https://ffmpeg.org/ffmpeg-filters.html#astats). FFmpeg is an external prerequisite with its own applicable license; it is not bundled.

Made for Cerebro Híbrido. Original project code is MIT licensed; no third-party assets are included.

## Related open-source tools

- [Cerebro Subtitle QA](https://github.com/danielconstante8-cyber/cerebro-subtitle-qa) — Check SRT/WebVTT timing and structure without editing captions.
- [Cerebro SEO Audit](https://github.com/danielconstante8-cyber/cerebro-seo-audit) — Review canonical, hreflang and metadata in a static directory or authorized sitemap.
- [Cerebro PDF Check](https://github.com/danielconstante8-cyber/cerebro-pdf-check) — Inspect PDF extractability and possible scans locally; no OCR.

More resources for creators: [Cerebro Híbrido](https://cerebrohibrido.com/recursos/creadores/).
