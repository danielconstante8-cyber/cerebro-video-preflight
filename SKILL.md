---
name: cerebro-video-preflight
description: Run local FFmpeg/FFprobe technical preflight on authorized video exports before publication. Check framing, codec metadata, duration, audio loudness, silence, possible clipping and optional full decode. Use for local media QA, not for uploading, editing, content moderation, copyright judgment or transcription.
---

# Cerebro Video Preflight

Use the bundled script for local files the user has authorized. Verify FFmpeg and FFprobe are in `PATH`. From this skill's folder:

```sh
python3 scripts/video_preflight.py path/to/video.mp4 --profile vertical --decode-video --json
```

- Choose `vertical`, `horizontal`, `square` or `any` from the delivery intent, not a guess about platform requirements. Default is vertical. Add `--max-duration-sec` only when the user has a duration target. Use `--compatibility` if the user specifically wants a broad SDR MP4 delivery reference. Run `--no-audio-scan` only if user needs a quick metadata check or FFmpeg is unavailable; disclose measurements skipped. FFprobe is required.
- Inspect `audio_analysis.status` and `video_decode`: a skipped, failed or timed-out scan never means pass. Each report lists `issues[]` with severity and code. Exit 0 means no errors, not no warnings; 1 means incomplete or failed check; 2 means warnings with `--strict-warnings` or invalid arguments (see stderr).
- Audio warnings (LUFS, true/sample peak, silence) are configurable review hints, not hard platform standards. Silence may be an intentional pause. A sample peak near full scale is a risk flag, not proof of audible clipping. Report measured values and quiet-segment times; suggest listening to those segments. Do not delete pauses, normalize audio or re-encode based on warnings alone. Check the selected audio track; with multitrack files specify `--audio-stream INDEX` when needed.
- The script cannot verify factual content, voice errors, subtitle sync, visible composition, copyright, monetization or platform acceptance. A passing full decode only reports whether FFmpeg detected decode errors. Keep the user's original intact and review the final export manually before approval. Use separate subtitle validation when relevant; do not upload or publish unless expressly requested and authorized.
- Answer in the user's language. The CLI diagnostics are English; explain them in Spanish when suitable.

## Ejemplo en español

«Revisa el short antes de publicar»: ejecuta con perfil vertical y analiza audio; si hay dos pausas largas indica sus tiempos y pide escucharlas o revisa la grabación autorizada. Si no se comprobó la imagen completa, dilo. Ningún aviso autoriza borrar contenido o subir el archivo.

## English example

“Preflight this exported video for a vertical feed.” Run the CLI, report actual dimensions, measured peaks, quiet intervals and decode status. Explain what remains unverified and preserve the source.
