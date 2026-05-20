"""
ATISA IA — Generador de voz con Kokoro (ef_dora, español, natural)
Requiere: kokoro-env
"""

import os, re, subprocess, sys, tempfile
from pathlib import Path
from docx import Document
from kokoro import KPipeline
import soundfile as sf
import numpy as np

VOICE      = "ef_dora"
SPEED      = 0.92
LANG       = "e"      # español
OUTPUT_DIR = Path("output/atisa_kokoro")
SAMPLE_RATE = 24000
PAUSE_MS   = 1200     # pausa entre slides en el audio completo
DOCX_PATH  = "/Users/luislopezdominguez/Downloads/ATISA_IA_Script_Completo.docx"


def extract_slide_scripts(docx_path: str) -> list[dict]:
    doc = Document(docx_path)
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    slide_pattern = re.compile(r"SLIDE\s+(\d+)\s+[·•]\s+(.+)", re.IGNORECASE)
    bracket_pattern = re.compile(r"\[.*?\]")
    slides, current_slide, in_script = [], None, False
    for para in paragraphs:
        m = slide_pattern.search(para)
        if m:
            if current_slide and current_slide["script"]:
                slides.append(current_slide)
            current_slide = {"slide_num": int(m.group(1)), "title": m.group(2).strip(), "script": []}
            in_script = False
            continue
        if current_slide is None:
            continue
        if re.match(r"^SCRIPT\s*:?\s*$", para, re.IGNORECASE):
            in_script = True
            continue
        if para.startswith("⏱") or re.match(r"⏱\s*Duración", para):
            in_script = False
            continue
        if not in_script:
            continue
        cleaned = bracket_pattern.sub("", para).strip()
        if cleaned:
            current_slide["script"].append(cleaned)
    if current_slide and current_slide["script"]:
        slides.append(current_slide)
    return slides


def wav_to_mp3(wav_path: str, mp3_path: str) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-i", wav_path, "-acodec", "libmp3lame", "-b:a", "128k", mp3_path],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
    )


def make_silence_array(ms: int) -> np.ndarray:
    return np.zeros(int(SAMPLE_RATE * ms / 1000), dtype=np.float32)


def concat_wav_files(file_list: list[str], output: str) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        for p in file_list:
            f.write(f"file '{Path(p).resolve()}'\n")
        list_file = f.name
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file,
             "-acodec", "libmp3lame", "-b:a", "128k", output],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
        )
    finally:
        os.unlink(list_file)


def generate_slide(pipeline: KPipeline, slide: dict, out_dir: Path) -> Path:
    text = " ".join(slide["script"])
    gen = pipeline(text, voice=VOICE, speed=SPEED)
    samples = [a for _, _, a in gen]
    audio = np.concatenate(samples)

    wav_path = out_dir / f"slide_{slide['slide_num']:02d}.wav"
    mp3_path = out_dir / f"slide_{slide['slide_num']:02d}.mp3"
    sf.write(str(wav_path), audio, SAMPLE_RATE)
    wav_to_mp3(str(wav_path), str(mp3_path))
    wav_path.unlink()  # borrar WAV, conservar solo MP3
    return mp3_path


def main():
    print("Extrayendo scripts del DOCX...")
    slides = extract_slide_scripts(DOCX_PATH)
    print(f"  {len(slides)} slides encontrados\n")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Cargando Kokoro ({VOICE}, speed={SPEED})...")
    pipeline = KPipeline(lang_code=LANG)
    print("  Listo.\n")

    slide_mp3s = []
    for slide in slides:
        words = sum(len(l.split()) for l in slide["script"])
        print(f"  Slide {slide['slide_num']:02d} · {slide['title'][:55]:<55} ~{words}w  ", end="", flush=True)
        mp3 = generate_slide(pipeline, slide, OUTPUT_DIR)
        dur = float(subprocess.check_output(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(mp3)], text=True).strip())
        print(f"→ {dur:.0f}s")
        slide_mp3s.append(mp3)

    # Concatenar todo
    print("\nConcatenando audio completo...")
    silence_path = OUTPUT_DIR / "silence.mp3"
    silence_wav = OUTPUT_DIR / "silence.wav"
    sf.write(str(silence_wav), make_silence_array(PAUSE_MS), SAMPLE_RATE)
    wav_to_mp3(str(silence_wav), str(silence_path))
    silence_wav.unlink()

    all_files = []
    for mp3 in slide_mp3s:
        all_files.append(str(mp3))
        all_files.append(str(silence_path))

    full_out = OUTPUT_DIR / "ATISA_IA_Dora_Completo.mp3"
    concat_wav_files(all_files, str(full_out))
    silence_path.unlink()

    size_mb = full_out.stat().st_size / (1024 * 1024)
    dur_total = float(subprocess.check_output(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(full_out)], text=True).strip())
    mins, secs = divmod(int(dur_total), 60)

    print(f"\n{'='*60}")
    print(f"  Audio completo: {full_out.name}")
    print(f"  Duración total: {mins}m {secs}s")
    print(f"  Tamaño:         {size_mb:.1f} MB")
    print(f"  Voz:            Kokoro {VOICE} ({SPEED}x speed)")
    print(f"  Slides MP3:     {OUTPUT_DIR.resolve()}")
    print(f"{'='*60}")

    subprocess.run(["open", str(OUTPUT_DIR)], check=False)
    subprocess.run(["open", str(full_out)], check=False)


if __name__ == "__main__":
    main()
