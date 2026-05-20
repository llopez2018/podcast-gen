# Podcast Generator — Open Source

Genera audio de podcast multi-voz desde cualquier narrativa de texto.
**Sin GPU. Sin API key. 100% local y gratuito.**

## Stack

| Herramienta | Rol |
|---|---|
| `edge-tts` | TTS gratuito (voces Microsoft Azure, sin API key) |
| `ffmpeg` | Concatenación de audio |
| `Claude` *(opcional)* | Convierte narrativa libre → script de podcast |

## Inicio rápido

```bash
# 1. Activar entorno
source .venv/bin/activate

# 2. Generar podcast desde un script con etiquetas
python3 podcast_generator.py mi_narrativa.txt -o output/mi_podcast.mp3

# 3. Dejar que Claude genere el script automáticamente
ANTHROPIC_API_KEY=sk-ant-... python3 podcast_generator.py mi_texto.txt --claude -o output/mi_podcast.mp3

# 4. Solo generar el script (sin audio)
ANTHROPIC_API_KEY=sk-ant-... python3 podcast_generator.py mi_texto.txt --claude --script-only
```

## Formato del script

```
[NARRADOR]: Bienvenidos al podcast sobre...
[HOST]: Hola, hoy hablamos de...
[GUEST]: Es un tema muy interesante...
```

Si el texto **no tiene etiquetas**, se narra con una sola voz (DEFAULT).

## Voces disponibles

| Etiqueta | Voz | Acento |
|---|---|---|
| `[HOST]` | es-MX-JorgeNeural | Masculino MX |
| `[GUEST]` | es-AR-ElenaNeural | Femenino AR |
| `[NARRADOR]` | es-ES-AlvaroNeural | Masculino ES |
| Sin etiqueta | es-MX-DaliaNeural | Femenino MX |

## Notebook interactivo

Abre `podcast_notebook.ipynb` en Jupyter para un flujo visual paso a paso.

## Añadir tu propia narrativa

1. Crea un archivo `.txt` con tu texto
2. Opción A: Añade etiquetas `[HOST]:`, `[GUEST]:`, `[NARRADOR]:` manualmente
3. Opción B: Usa `--claude` para que Claude las genere automáticamente

## Alternativas open source exploradas

- **[Podcastfy](https://github.com/souzatharsis/podcastfy)** — 6.2k ⭐ más completo pero requiere API keys
- **[Open Notebook](https://github.com/lfnovo/open-notebook)** — 6.1k ⭐ app web self-hosted
- **[Bark](https://github.com/suno-ai/bark)** — 45k ⭐ generativo, requiere GPU
- **[Coqui TTS](https://github.com/coqui-ai/TTS)** — 45k ⭐ producción, múltiples idiomas
- **[Kokoro TTS](https://github.com/nazdridoy/kokoro-tts)** — ligero, sin GPU, muy buena calidad
