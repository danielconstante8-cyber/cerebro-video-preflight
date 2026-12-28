# Cerebro Video Preflight

**Revisión técnica local de videos antes de publicar.** Útil para descubrir problemas de formato, dimensiones, audio y decodificación en el archivo final sin subirlo ni modificarlo.

[English](README.md) · [Skill para agentes](SKILL.md) · [Licencia MIT](LICENSE)

## Instalación y uso

Necesitas Python 3.10+ y FFmpeg/FFprobe en `PATH` ([descargas oficiales](https://ffmpeg.org/download.html)). No requiere librerías Python externas ni cuentas. En esta carpeta:

```sh
python3 scripts/video_preflight.py mi-video.mp4
python3 scripts/video_preflight.py mi-video.mp4 --profile vertical --decode-video --compatibility
python3 scripts/video_preflight.py mi-video.mp4 --json > informe.json
python3 scripts/video_preflight.py mi-video.mp4 --profile horizontal --max-duration-sec 120
```

En Windows usa `py -3` si es el comando disponible. Pon entre comillas las rutas con espacios. `--profile any` omite comparaciones de proporción y resolución. `--no-audio-scan` permite usar solo FFprobe para metadatos; `--timeout 600` amplía el límite de cada proceso si el archivo es largo.

| Revisión | Qué obtiene |
|---|---|
| Video | Códec, píxeles, rotación, proporción de visualización, fps promedio/nominal; duración, tamaño y formato de contenedor |
| Proporción | Vertical 1080×1920, horizontal 1920×1080, cuadrado 1080×1080: referencias, no requisitos universales |
| Audio | LUFS integrado, pico verdadero estimado dBTP y pico de muestras decodificadas dBFS |
| Pausas | Tramos por debajo del umbral de silencio configurado; escucha antes de recortarlos |
| Riesgo de saturación | Muestras cerca de escala completa, no prueba de distorsión o clipping audible |
| Decodificación | `--decode-video` examina el flujo completo de video; el análisis de audio decodifica el audio seleccionado |
| Compatibilidad | `--compatibility` compara con MP4/H.264/AAC/yuv420p SDR; otro formato puede ser válido |

Elige otro flujo mediante el índice global de FFprobe: `--video-stream 0` / `--audio-stream 1`. Por defecto analiza el flujo marcado como principal o el primero elegible; una imagen de portada adjunta no se considera video. Para archivos con índices distintos ejecuta uno por uno.

Los límites de revisión por defecto de audio son -24 a -10 LUFS, alerta de pico verdadero a -1 dBTP y silencio inferior a -45 dB durante 0,7 s. **Son criterios orientativos configurables, no reglas de una plataforma.**

```sh
python3 scripts/video_preflight.py mi-video.mp4 --min-lufs -23 --max-lufs -12 \
  --true-peak-warn -1 --silence-db -42 --silence-sec 1 --timeout 600
```

Salida 0: sin error técnico detectado, puede haber avisos. Salida 1: error de entrada, lectura, análisis o decodificación. Salida 2 con `--strict-warnings`: hay avisos sin errores. El parser también usa 2 con argumentos inválidos. El JSON no incluye etiquetas de título/autor ni logs originales; sí rutas de archivo y marcas de tiempo. Los valores nulos indican medición no disponible/no finita; no equivalen a cero. Consulta el campo de estado para saber si se hizo el análisis de audio/decodificación.

## Ejemplo sintético

```sh
ffmpeg -hide_banner -nostdin -f lavfi -i "testsrc2=size=180x320:rate=25:duration=3" \
  -f lavfi -i "sine=frequency=1000:sample_rate=48000:duration=3,volume=0:enable='between(t,1,2)'" \
  -c:v mpeg4 -q:v 5 -c:a aac -shortest demo.mp4
python3 scripts/video_preflight.py demo.mp4 --decode-video
```

Se genera una imagen sintética con un tono aislado, sin música ni grabaciones ajenas. El tamaño reducido y la pausa permiten probar advertencias. Las mediciones exactas dependen de la versión de FFmpeg y del códec. Si ya existe `demo.mp4`, elige otro nombre. No se incluyen archivos multimedia binarios en el proyecto.

## Límites y privacidad

Solo admite archivos regulares locales, limita protocolos/formato de entrada y ejecuta FFmpeg/FFprobe sin shell. No sube videos, no modifica originales ni implementa telemetría. Mantén FFmpeg actualizado: esta herramienta no es una sandbox de seguridad. El escaneo completo puede consumir CPU/memoria y tiempo. Si compartes informes, oculta las rutas sensibles.

No comprueba derechos de autor, políticas de monetización, calidad editorial, contenido de pantalla, repetición de frases, errores de voz ni sincronía real voz-imagen. No certifica tasa constante de fotogramas ni garantiza que una plataforma acepte el archivo. Los tramos silenciosos solo corresponden al flujo de audio elegido y decodificado; no miden huecos externos de tiempo u otras pistas. El oído y la revisión visual siguen siendo imprescindibles. Nunca cortes una pausa o normalices el audio automáticamente por un aviso.

Para corregir tiempos y subtítulos, usa el [editor SRT/VTT de Cerebro Híbrido](https://cerebrohibrido.com/utilidades/editor-de-subtitulos-srt-vtt/) y para estimar peso, la [calculadora de bitrate](https://cerebrohibrido.com/utilidades/calculadora-de-bitrate-y-peso-de-video/). Este repositorio no incluye esas herramientas.

## Pruebas

```sh
python3 -m unittest discover -s tests -v
```

Las pruebas generan medios temporales sintéticos y verifican el CLI real, los avisos, los errores y que el SHA-256 del original no cambia. Sin FFmpeg/FFprobe, se omiten las pruebas de integración. Verificado en Linux con Python 3.12 y FFmpeg/FFprobe 7.1.6; no probado directamente en macOS/Windows.

Documentación oficial: [FFprobe](https://ffmpeg.org/ffprobe.html), [ebur128](https://ffmpeg.org/ffmpeg-filters.html#ebur128), [silencedetect](https://ffmpeg.org/ffmpeg-filters.html#silencedetect), [astats](https://ffmpeg.org/ffmpeg-filters.html#astats). FFmpeg es una dependencia externa con sus propias condiciones de licencia y no se distribuye aquí.

## Herramientas de código abierto relacionadas

- [Cerebro Subtitle QA](https://github.com/danielconstante8-cyber/cerebro-subtitle-qa) — Revisa estructura y tiempos de SRT/WebVTT sin modificar subtítulos.
- [Cerebro SEO Audit](https://github.com/danielconstante8-cyber/cerebro-seo-audit) — Revisa canonical, hreflang y metadatos de un directorio estático o sitemap autorizado.
- [Cerebro PDF Check](https://github.com/danielconstante8-cyber/cerebro-pdf-check) — Revisa texto extraíble y posibles escaneos de PDF local; no realiza OCR.

Más recursos para creadores: [Cerebro Híbrido](https://cerebrohibrido.com/recursos/creadores/).
