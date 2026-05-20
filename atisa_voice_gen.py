"""
ATISA IA — Generador de voz por slide
Lee el script del DOCX y genera un MP3 por slide + uno completo.
"""

import asyncio
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import edge_tts
from docx import Document

# Voz única para todo el PPT (presentador profesional masculino Mexico)
VOICE = "es-MX-JorgeNeural"
OUTPUT_DIR = Path("output/atisa_slides")
PAUSE_BETWEEN_SLIDES_MS = 1500   # pausa entre slides en el audio completo


# ---------------------------------------------------------------------------
# Extraer scripts del DOCX
# ---------------------------------------------------------------------------

def extract_slide_scripts(docx_path: str) -> list[dict]:
    """
    Devuelve lista de dicts: {slide_num, title, script}
    - Elimina líneas en [CORCHETES] (instrucciones para el presentador)
    - Omite el bloque de instrucciones inicial
    """
    doc = Document(docx_path)
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

    slide_pattern = re.compile(r"SLIDE\s+(\d+)\s+[·•]\s+(.+)", re.IGNORECASE)
    bracket_pattern = re.compile(r"\[.*?\]")

    slides = []
    current_slide = None
    in_script = False

    for para in paragraphs:
        # Detectar cabecera de slide
        m = slide_pattern.search(para)
        if m:
            if current_slide and current_slide["script"]:
                slides.append(current_slide)
            current_slide = {
                "slide_num": int(m.group(1)),
                "title": m.group(2).strip(),
                "script": [],
            }
            in_script = False
            continue

        if current_slide is None:
            continue  # Aún en el bloque de instrucciones iniciales

        # Detectar inicio del bloque SCRIPT
        if re.match(r"^SCRIPT\s*:?\s*$", para, re.IGNORECASE):
            in_script = True
            continue

        # Detectar línea de duración / contexto (no es script)
        if para.startswith("⏱") or re.match(r"⏱\s*Duración", para):
            in_script = False
            continue

        if not in_script:
            continue

        # Limpiar instrucciones entre [corchetes] de la línea
        cleaned = bracket_pattern.sub("", para).strip()
        # Si la línea era solo un corchete, omitirla
        if not cleaned:
            continue

        current_slide["script"].append(cleaned)

    # Agregar el último slide
    if current_slide and current_slide["script"]:
        slides.append(current_slide)

    return slides


# ---------------------------------------------------------------------------
# TTS con edge-tts
# ---------------------------------------------------------------------------

async def _synthesize(text: str, voice: str, out_path: str) -> None:
    communicate = edge_tts.Communicate(text, voice, rate="+5%", pitch="-2Hz")
    await communicate.save(out_path)


def _make_silence(duration_ms: int, out_path: str) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi",
         "-i", f"anullsrc=r=24000:cl=mono",
         "-t", str(duration_ms / 1000),
         "-q:a", "9", "-acodec", "libmp3lame", out_path],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )


def _concat_mp3s(file_list: list[str], output: str) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        for p in file_list:
            f.write(f"file '{p}'\n")
        list_file = f.name
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file,
             "-acodec", "libmp3lame", "-b:a", "128k", output],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )
    finally:
        os.unlink(list_file)


def generate_slide_audio(slide: dict, out_dir: Path) -> Path:
    """Genera el MP3 para un slide. Devuelve la ruta del archivo."""
    num = slide["slide_num"]
    text = " ".join(slide["script"])

    out_path = out_dir / f"slide_{num:02d}.mp3"

    with tempfile.TemporaryDirectory() as tmp:
        seg_file = os.path.join(tmp, "seg.mp3")
        asyncio.run(_synthesize(text, VOICE, seg_file))

        # Copiar con ffmpeg para asegurar formato estándar
        subprocess.run(
            ["ffmpeg", "-y", "-i", seg_file,
             "-acodec", "libmp3lame", "-b:a", "128k", str(out_path)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )

    return out_path


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    docx_path = "/Users/luislopezdominguez/Downloads/ATISA_IA_Script_Completo.docx"

    print("Extrayendo scripts del DOCX...")
    slides = extract_slide_scripts(docx_path)
    print(f"  Slides encontrados: {len(slides)}")
    for s in slides:
        words = sum(len(line.split()) for line in s["script"])
        print(f"  Slide {s['slide_num']:02d} · {s['title'][:50]:<50} ~{words} palabras")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Guardar scripts como txt para referencia
    scripts_txt = OUTPUT_DIR / "scripts_extraidos.txt"
    with open(scripts_txt, "w", encoding="utf-8") as f:
        for s in slides:
            f.write(f"\n{'='*60}\n")
            f.write(f"SLIDE {s['slide_num']:02d} · {s['title']}\n")
            f.write(f"{'='*60}\n")
            f.write("\n".join(s["script"]) + "\n")
    print(f"\nScripts guardados en: {scripts_txt}")

    print(f"\nGenerando audio por slide (voz: {VOICE})...\n")
    slide_files = []
    for slide in slides:
        print(f"  Slide {slide['slide_num']:02d} — {slide['title'][:55]}...", end=" ", flush=True)
        mp3_path = generate_slide_audio(slide, OUTPUT_DIR)
        slide_files.append(mp3_path)
        size_kb = mp3_path.stat().st_size // 1024
        print(f"OK  ({size_kb} KB)")

    # Generar audio completo concatenado
    print("\nConcatenando audio completo...")
    full_output = OUTPUT_DIR / "ATISA_IA_Completo.mp3"
    silence_path = OUTPUT_DIR / "pause_tmp.mp3"
    _make_silence(PAUSE_BETWEEN_SLIDES_MS, str(silence_path))
    try:
        all_files = []
        for mp3 in slide_files:
            all_files.append(str(mp3.resolve()))
            all_files.append(str(silence_path.resolve()))
        _concat_mp3s(all_files, str(full_output))
    finally:
        silence_path.unlink(missing_ok=True)

    size_mb = full_output.stat().st_size / (1024 * 1024)
    print(f"\nAudio completo: {full_output}")
    print(f"Tamaño: {size_mb:.1f} MB")
    print(f"\nArchivos generados en: {OUTPUT_DIR.resolve()}")
    print("\nListo para usar en la presentación de ATISA!")

    # Abrir carpeta de salida
    subprocess.run(["open", str(OUTPUT_DIR)], check=False)


if __name__ == "__main__":
    main()
