"""
Podcast Generator — edge-tts + Claude
Convierte una narrativa en audio podcast multi-voz.

Formato del script:
  [HOST]: texto del host
  [GUEST]: texto del invitado
  [NARRADOR]: texto narrado (voz neutral)

Si el texto no tiene etiquetas, se genera como narración de una sola voz.
"""

import asyncio
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import edge_tts

# ---------------------------------------------------------------------------
# Voces disponibles (edge-tts, gratuito, sin API key)
# ---------------------------------------------------------------------------
VOICES = {
    "HOST":      "es-MX-JorgeNeural",     # Hombre MX — host principal
    "GUEST":     "es-AR-ElenaNeural",     # Mujer AR — invitada
    "NARRADOR":  "es-ES-AlvaroNeural",    # Hombre ES — narrador
    "DEFAULT":   "es-MX-DaliaNeural",     # Mujer MX — voz única
}

PAUSE_MS = 600   # pausa entre segmentos (ms)


async def _synthesize(text: str, voice: str, out_path: str) -> None:
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(out_path)


def text_to_segments(narrative: str) -> list[dict]:
    """Parsea el script en segmentos {speaker, text}."""
    import re
    segments = []
    pattern = re.compile(r"^\[(HOST|GUEST|NARRADOR)\]:\s*(.+)", re.IGNORECASE)
    for line in narrative.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        m = pattern.match(line)
        if m:
            segments.append({"speaker": m.group(1).upper(), "text": m.group(2).strip()})
        else:
            segments.append({"speaker": "DEFAULT", "text": line})
    return segments


def _make_silence_mp3(duration_ms: int, out_path: str) -> None:
    """Genera un archivo MP3 de silencio usando ffmpeg."""
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", f"anullsrc=r=24000:cl=mono",
            "-t", str(duration_ms / 1000),
            "-q:a", "9", "-acodec", "libmp3lame",
            out_path,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )


def _concat_mp3s(file_list: list[str], output: str) -> None:
    """Concatena múltiples MP3 con ffmpeg usando un archivo de lista."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        for p in file_list:
            f.write(f"file '{p}'\n")
        list_file = f.name
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file,
             "-acodec", "libmp3lame", "-b:a", "128k", output],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
    finally:
        os.unlink(list_file)


def generate_podcast(
    narrative: str,
    output_path: str = "podcast_output.mp3",
    add_intro_pause: bool = True,
) -> str:
    """
    Genera el podcast completo y devuelve la ruta del archivo final.
    """
    segments = text_to_segments(narrative)
    if not segments:
        raise ValueError("La narrativa está vacía o no tiene contenido.")

    print(f"  Procesando {len(segments)} segmento(s)...")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        audio_files = []

        # Silencio inicial
        if add_intro_pause:
            intro = os.path.join(tmp, "intro_silence.mp3")
            _make_silence_mp3(500, intro)
            audio_files.append(intro)

        silence_path = os.path.join(tmp, "pause.mp3")
        _make_silence_mp3(PAUSE_MS, silence_path)

        for i, seg in enumerate(segments):
            voice = VOICES.get(seg["speaker"], VOICES["DEFAULT"])
            seg_file = os.path.join(tmp, f"seg_{i:04d}.mp3")
            print(f"  [{i+1}/{len(segments)}] {seg['speaker']} — {seg['text'][:60]}...")
            asyncio.run(_synthesize(seg["text"], voice, seg_file))
            audio_files.append(seg_file)
            audio_files.append(silence_path)

        _concat_mp3s(audio_files, str(out))

    print(f"\n  Podcast guardado en: {out.resolve()}")
    return str(out.resolve())


# ---------------------------------------------------------------------------
# Generador de script con Claude (opcional)
# ---------------------------------------------------------------------------
def generate_script_with_claude(narrative: str, style: str = "podcast") -> str:
    """
    Usa Claude para convertir una narrativa libre en un script de podcast
    con etiquetas [HOST], [GUEST], [NARRADOR].
    """
    import anthropic
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise EnvironmentError("Falta ANTHROPIC_API_KEY en las variables de entorno.")

    client = anthropic.Anthropic(api_key=api_key)
    system = (
        "Eres un guionista de podcasts en español. Convierte la narrativa del usuario en un "
        "script de podcast con exactamente este formato por línea:\n"
        "[HOST]: texto\n[GUEST]: texto\n[NARRADOR]: texto (para narración o contexto)\n\n"
        "Reglas:\n"
        "- Mantén el contenido fiel a la narrativa original\n"
        "- Distribuye el contenido naturalmente entre HOST y GUEST\n"
        "- Usa NARRADOR solo para introducir secciones o dar contexto\n"
        "- Responde SOLO con el script, sin explicaciones adicionales\n"
        "- Escribe en español natural y conversacional"
    )
    prompt = f"Convierte esta narrativa en un script de podcast:\n\n{narrative}"

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        system=system,
        messages=[{"role": "user", "content": prompt}],
    )
    return message.content[0].text


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Genera un podcast desde una narrativa de texto.")
    parser.add_argument("input", help="Archivo .txt con la narrativa o script")
    parser.add_argument("-o", "--output", default="output/podcast.mp3", help="Archivo de salida .mp3")
    parser.add_argument(
        "--claude",
        action="store_true",
        help="Usa Claude para convertir la narrativa a formato podcast automáticamente",
    )
    parser.add_argument(
        "--script-only",
        action="store_true",
        help="Solo genera el script (no el audio), requiere --claude",
    )
    args = parser.parse_args()

    text = Path(args.input).read_text(encoding="utf-8")

    if args.claude:
        print("Generando script con Claude...")
        script = generate_script_with_claude(text)
        script_path = Path(args.output).with_suffix(".script.txt")
        script_path.parent.mkdir(parents=True, exist_ok=True)
        script_path.write_text(script, encoding="utf-8")
        print(f"Script guardado en: {script_path}")
        if args.script_only:
            print(script)
            sys.exit(0)
        text = script

    print("Generando audio...")
    generate_podcast(text, args.output)
