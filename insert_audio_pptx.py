"""
Inserta un MP3 por slide en el PPTX con autoplay al entrar al slide.
Usa manipulación directa del ZIP/XML (python-pptx no soporta audio nativo).

Fixes vs versión anterior:
  - delay="0" en lugar de delay="indefin" → autoplay real sin clic
  - usa <p:sp> invisible en vez de <p:pic> con blip vacío (más compatible)
  - IDs de forma calculados para no colisionar con shapes existentes
"""

import os
import shutil
import zipfile
from pathlib import Path
from lxml import etree

REL_AUDIO    = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/audio"
CONTENT_MP3  = "audio/mpeg"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_PKG = "http://schemas.openxmlformats.org/package/2006/relationships"


def _serialize(root) -> bytes:
    """Serializa con comillas dobles en el XML declaration (PowerPoint lo requiere)."""
    raw = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    # lxml produce comillas simples: <?xml version='1.0' ...?>  → reemplazar por dobles
    return raw.replace(b"<?xml version='1.0' encoding='UTF-8' standalone='yes'?>",
                       b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>')


def _next_rel_id(rels_root) -> str:
    existing = [
        int(rel.get("Id", "rId0").replace("rId", ""))
        for rel in rels_root
        if rel.get("Id", "").startswith("rId") and rel.get("Id", "rId0")[3:].isdigit()
    ]
    return f"rId{max(existing, default=0) + 1}"


def _max_shape_id(slide_root) -> int:
    ids = [
        int(el.get("id", "0"))
        for el in slide_root.iter()
        if el.get("id", "").isdigit()
    ]
    return max(ids, default=0)


def _audio_sp_xml(shape_id: int, rel_id: str) -> bytes:
    """
    Shape invisible fuera del área visible que referencia el audio.
    Usa <p:sp> (no <p:pic>) para evitar requerir un blip/imagen válida.
    Incluye txBody mínimo (requerido por el esquema OOXML para p:sp).
    Sin hlinkClick — el autoplay se maneja solo por timing, no por clic.
    Posición y=7315200 > altura del slide (6858000) → invisible en presentación.
    """
    return f"""<p:sp xmlns:p="{NS_P}" xmlns:a="{NS_A}" xmlns:r="{NS_R}">
  <p:nvSpPr>
    <p:cNvPr id="{shape_id}" name="Audio{shape_id}"/>
    <p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>
    <p:nvPr>
      <p:audioFile r:link="{rel_id}"/>
    </p:nvPr>
  </p:nvSpPr>
  <p:spPr>
    <a:xfrm><a:off x="0" y="7315200"/><a:ext cx="457200" cy="457200"/></a:xfrm>
    <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
    <a:noFill/>
  </p:spPr>
  <p:txBody>
    <a:bodyPr/>
    <a:lstStyle/>
    <a:p/>
  </p:txBody>
</p:sp>""".encode("utf-8")


def _timing_xml(shape_id: int) -> bytes:
    """
    Timing para autoplay al entrar al slide (delay="0").
    La diferencia clave frente a delay="indefin" (espera clic):
    delay="0" dispara la animación automáticamente al entrar al slide.
    """
    return f"""<p:timing xmlns:p="{NS_P}" xmlns:a="{NS_A}">
  <p:tnLst>
    <p:par>
      <p:cTn id="1" dur="indefin" restart="whenNotActive" nodeType="tmRoot">
        <p:childTnLst>
          <p:seq concurrent="1" nextAc="seek">
            <p:cTn id="2" dur="indefin" nodeType="mainSeq">
              <p:childTnLst>
                <p:par>
                  <p:cTn id="3" fill="hold">
                    <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                    <p:childTnLst>
                      <p:par>
                        <p:cTn id="4" fill="hold">
                          <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                          <p:childTnLst>
                            <p:par>
                              <p:cTn id="5" dur="indefin" fill="hold">
                                <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                                <p:childTnLst>
                                  <p:audio>
                                    <p:cMediaNode vol="100000" mute="0" numSld="0" showWhenStopped="0">
                                      <p:cTn id="6" fill="hold" display="0">
                                        <p:stCondLst><p:cond event="onBegin" delay="0" refNode="5"/></p:stCondLst>
                                      </p:cTn>
                                      <p:tgtEl><p:spTgt spid="{shape_id}"/></p:tgtEl>
                                    </p:cMediaNode>
                                  </p:audio>
                                </p:childTnLst>
                              </p:cTn>
                            </p:par>
                          </p:childTnLst>
                        </p:cTn>
                      </p:par>
                    </p:childTnLst>
                  </p:cTn>
                </p:par>
              </p:childTnLst>
            </p:cTn>
            <p:prevCondLst><p:cond evt="onPrevClick" delay="0"><p:tn/></p:cond></p:prevCondLst>
            <p:nextCondLst><p:cond evt="onNextClick" delay="0"><p:tn/></p:cond></p:nextCondLst>
          </p:seq>
        </p:childTnLst>
      </p:cTn>
    </p:par>
  </p:tnLst>
  <p:bldLst/>
</p:timing>""".encode("utf-8")


def insert_audio_into_pptx(pptx_path: str, audio_dir: str, output_path: str) -> None:
    audio_dir   = Path(audio_dir)
    pptx_path   = Path(pptx_path)
    output_path = Path(output_path)

    shutil.copy2(pptx_path, output_path)

    with zipfile.ZipFile(output_path, "r") as zin:
        names      = zin.namelist()
        slide_xmls = sorted(
            [n for n in names
             if n.startswith("ppt/slides/slide") and n.endswith(".xml") and "_rels" not in n],
            key=lambda s: int(s.replace("ppt/slides/slide", "").replace(".xml", ""))
        )
        all_contents = {n: zin.read(n) for n in names}

    print(f"  {len(slide_xmls)} slides en el PPTX")

    inserted = 0
    for idx, slide_xml_path in enumerate(slide_xmls):
        slide_num = idx + 1
        mp3_file  = audio_dir / f"slide_{slide_num:02d}.mp3"

        if not mp3_file.exists():
            print(f"  [!] slide_{slide_num:02d}.mp3 no encontrado — saltando")
            continue

        mp3_data   = mp3_file.read_bytes()
        media_name = f"ppt/media/audio_slide{slide_num:02d}.mp3"

        # --- Relaciones del slide ---
        rels_path = f"ppt/slides/_rels/slide{slide_num}.xml.rels"
        if rels_path in all_contents:
            rels_root = etree.fromstring(all_contents[rels_path])
        else:
            rels_root = etree.fromstring(
                b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>'
            )

        audio_rel_id = _next_rel_id(rels_root)
        rel_elem = etree.SubElement(rels_root, "Relationship")
        rel_elem.set("Id", audio_rel_id)
        rel_elem.set("Type", REL_AUDIO)
        rel_elem.set("Target", f"../media/audio_slide{slide_num:02d}.mp3")
        all_contents[rels_path] = _serialize(rels_root)

        # --- XML del slide ---
        slide_root = etree.fromstring(all_contents[slide_xml_path])

        # ID de forma único (mayor que todos los existentes)
        shape_id = _max_shape_id(slide_root) + 10

        # Buscar spTree
        spTree = slide_root.find(f".//{{{NS_P}}}spTree")

        # Agregar pic de audio invisible
        pic_elem = etree.fromstring(_audio_sp_xml(shape_id, audio_rel_id))
        if spTree is not None:
            spTree.append(pic_elem)

        # Agregar / reemplazar timing
        existing_timing = slide_root.find(f"{{{NS_P}}}timing")
        if existing_timing is not None:
            slide_root.remove(existing_timing)
        slide_root.append(etree.fromstring(_timing_xml(shape_id)))

        all_contents[slide_xml_path] = _serialize(slide_root)
        all_contents[media_name] = mp3_data

        size_kb = len(mp3_data) // 1024
        print(f"  Slide {slide_num:02d}  shape_id={shape_id}  rel={audio_rel_id}  {size_kb} KB")
        inserted += 1

    # Content_Types.xml — solo agregar extensión mp3 si no existe
    ct_path  = "[Content_Types].xml"
    ct_root  = etree.fromstring(all_contents[ct_path])
    ct_ns    = "http://schemas.openxmlformats.org/package/2006/content-types"
    existing_exts = {e.get("Extension") for e in ct_root.findall(f"{{{ct_ns}}}Default")}
    if "mp3" not in existing_exts:
        d = etree.SubElement(ct_root, f"{{{ct_ns}}}Default")
        d.set("Extension", "mp3")
        d.set("ContentType", CONTENT_MP3)
    all_contents[ct_path] = _serialize(ct_root)

    # Reescribir ZIP
    tmp_path = output_path.with_suffix(".tmp.pptx")
    with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, data in all_contents.items():
            zout.writestr(name, data)
    tmp_path.replace(output_path)

    size_mb = output_path.stat().st_size / (1024 * 1024)
    print(f"\n  Slides con audio: {inserted}/{len(slide_xmls)}")
    print(f"  PPTX guardado:    {output_path}")
    print(f"  Tamaño:           {size_mb:.1f} MB")


if __name__ == "__main__":
    pptx_in   = "/Users/luislopezdominguez/Downloads/ATISA_IA_Capacitacion_Final.pptx"
    audio_dir = "/Users/luislopezdominguez/Documents/Proyectos/Experimentos/podcast-gen/output/atisa_kokoro"
    pptx_out  = "/Users/luislopezdominguez/Downloads/ATISA_IA_ConVoz_Final.pptx"

    print("Insertando audio Kokoro (ef_dora) en cada slide del PPTX...")
    insert_audio_into_pptx(pptx_in, audio_dir, pptx_out)
    print("\nAbriendo presentación...")
    import subprocess
    subprocess.run(["open", pptx_out])
