#!/usr/bin/env python3
"""Generate deterministic, original reading fixtures using only the standard library.

Run this file from any directory. PDF validation uses the host pdfinfo/pdftotext
utilities; these are validation tools, not dependencies of the document files.
All wording is original test data and may be freely reused in ResumeBench.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent / "resources"
PDF_NAME = "ResumeBench Reading Sample.pdf"
EPUB_NAME = "ResumeBench Weekend Guide.epub"
PDF_PAGES = [
    ("Page 1", "Travel Planning", [
        "Pack a blue notebook for the weekend trip.",
        "The train leaves at nine in the morning.",
        "A short walk begins beside the quiet lake.",
    ]),
    ("Page 2", "Reading Break", [
        "Read one chapter after lunch.",
        "Keep a bookmark on this reading page.",
        "The green library opens on Saturday.",
    ]),
    ("Page 3", "Return Journey", [
        "Write three notes before returning home.",
        "Leave the red suitcase beside the door.",
        "Plan another calm weekend next month.",
    ]),
]
CHAPTERS = [
    ("chapter1", "Weekend Reading", [
        "Choose a quiet place for a short reading break.",
        "The blue notebook holds a list of books for Saturday.",
        "Read one chapter and save a bookmark before lunch.",
    ]),
    ("chapter2", "Trail Walk", [
        "Take a gentle walk beside the lake on Sunday.",
        "Carry water and a small green map in your bag.",
        "Return before sunset and write three notes about the walk.",
    ]),
]


def pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def generate_pdf(path: Path) -> None:
    # Objects: catalog 1, pages 2, Helvetica 3, page/content pairs 4..9, info 10.
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [4 0 R 6 0 R 8 0 R] /Count 3 >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for index, (label, heading, lines) in enumerate(PDF_PAGES):
        commands = ["BT", "/F1 12 Tf", "72 740 Td",
                    "(ResumeBench Reading Sample) Tj", "/F1 30 Tf", "0 -62 Td",
                    f"({pdf_escape(label)}) Tj", "/F1 18 Tf", "0 -42 Td",
                    f"({pdf_escape(heading)}) Tj", "/F1 14 Tf", "0 -42 Td"]
        for line in lines:
            commands += [f"({pdf_escape(line)}) Tj", "0 -30 Td"]
        commands += ["ET", "BT /F1 10 Tf 72 56 Td",
                     f"(Original ResumeBench test document - {index + 1} of 3) Tj", "ET"]
        stream = ("\n".join(commands) + "\n").encode("ascii")
        content_id = 5 + 2 * index
        objects.append((f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                        f"/Resources << /Font << /F1 3 0 R >> >> "
                        f"/Contents {content_id} 0 R >>").encode("ascii"))
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
                       + stream + b"endstream")
    objects.append(b"<< /Title (ResumeBench Reading Sample) /Author (ResumeBench) "
                   b"/Subject (Original three-page reading fixture) "
                   b"/Creator (ResumeBench fixture generator) "
                   b"/CreationDate (D:20260923000000Z) /ModDate (D:20260923000000Z) >>")
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode("ascii") + obj + b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend((f"trailer\n<< /Size {len(offsets)} /Root 1 0 R /Info 10 0 R >>\n"
                   f"startxref\n{xref_offset}\n%%EOF\n").encode("ascii"))
    path.write_bytes(output)


def zip_entry(archive: ZipFile, name: str, content: str, compressed: bool = True) -> None:
    entry = ZipInfo(name, date_time=(2026, 9, 23, 0, 0, 0))
    entry.compress_type = ZIP_DEFLATED if compressed else ZIP_STORED
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    archive.writestr(entry, content.encode("utf-8"))


def xhtml(title: str, body: str) -> str:
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" '
            'xmlns:epub="http://www.idpf.org/2007/ops" lang="en" xml:lang="en">'
            f'<head><title>{title}</title><meta charset="utf-8"/></head>'
            f'<body>{body}</body></html>\n')


def generate_epub(path: Path) -> None:
    container = '''<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles><rootfile full-path="EPUB/package.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>
'''
    package = '''<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="book-id" xml:lang="en">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="book-id">urn:uuid:7d3c6d3b-ecef-4d65-a1a9-dcb5629f4a8b</dc:identifier>
    <dc:title>ResumeBench Weekend Guide</dc:title>
    <dc:creator>ResumeBench</dc:creator><dc:language>en</dc:language>
    <dc:rights>Original test content; freely reusable in ResumeBench.</dc:rights>
    <meta property="dcterms:modified">2026-09-23T00:00:00Z</meta>
  </metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="chapter1" href="chapter1.xhtml" media-type="application/xhtml+xml"/>
    <item id="chapter2" href="chapter2.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine><itemref idref="chapter1"/><itemref idref="chapter2"/></spine>
</package>
'''
    nav = xhtml("ResumeBench Weekend Guide", '<h1>ResumeBench Weekend Guide</h1>'
                '<nav epub:type="toc" id="toc"><h2>Contents</h2><ol>'
                '<li><a href="chapter1.xhtml">Weekend Reading</a></li>'
                '<li><a href="chapter2.xhtml">Trail Walk</a></li></ol></nav>')
    with ZipFile(path, "w") as archive:
        zip_entry(archive, "mimetype", "application/epub+zip", compressed=False)
        zip_entry(archive, "META-INF/container.xml", container)
        zip_entry(archive, "EPUB/package.opf", package)
        zip_entry(archive, "EPUB/nav.xhtml", nav)
        for chapter_id, title, paragraphs in CHAPTERS:
            body = f'<section epub:type="chapter" id="{chapter_id}"><h1>{title}</h1>'
            body += "".join(f"<p>{paragraph}</p>" for paragraph in paragraphs) + "</section>"
            zip_entry(archive, f"EPUB/{chapter_id}.xhtml", xhtml(title, body))


def validate_pdf(path: Path) -> dict:
    info = subprocess.run(["pdfinfo", str(path)], check=True, text=True, capture_output=True).stdout
    parsed_info = dict(line.split(":", 1) for line in info.splitlines() if ":" in line)
    assert int(parsed_info["Pages"].strip()) == 3
    assert parsed_info["Title"].strip() == "ResumeBench Reading Sample"
    pages = []
    for number, (label, heading, lines) in enumerate(PDF_PAGES, start=1):
        text = subprocess.run(["pdftotext", "-f", str(number), "-l", str(number), str(path), "-"],
                              check=True, text=True, capture_output=True).stdout
        assert all(expected in text for expected in [label, heading, *lines])
        pages.append({"page": number, "heading": heading, "text_lines": lines, "text_verified": True})
    return {"pdfinfo": "passed", "pdftotext_per_page": "passed", "pages": pages}


def validate_epub(path: Path) -> dict:
    ns = {"c": "urn:oasis:names:tc:opendocument:xmlns:container",
          "opf": "http://www.idpf.org/2007/opf", "dc": "http://purl.org/dc/elements/1.1/",
          "x": "http://www.w3.org/1999/xhtml"}
    with ZipFile(path) as archive:
        assert archive.testzip() is None
        assert archive.infolist()[0].filename == "mimetype"
        assert archive.infolist()[0].compress_type == ZIP_STORED
        assert archive.read("mimetype") == b"application/epub+zip"
        container = ET.fromstring(archive.read("META-INF/container.xml"))
        assert container.find("c:rootfiles/c:rootfile", ns).get("full-path") == "EPUB/package.opf"
        package = ET.fromstring(archive.read("EPUB/package.opf"))
        assert package.get("version") == "3.0"
        assert package.find("opf:metadata/dc:title", ns).text == "ResumeBench Weekend Guide"
        assert package.find("opf:metadata/dc:language", ns).text == "en"
        manifest = {item.get("id"): item for item in package.findall("opf:manifest/opf:item", ns)}
        for item in manifest.values():
            ET.fromstring(archive.read("EPUB/" + item.get("href")))
        assert manifest["nav"].get("properties") == "nav"
        assert [item.get("idref") for item in package.findall("opf:spine/opf:itemref", ns)] == ["chapter1", "chapter2"]
        nav = ET.fromstring(archive.read("EPUB/nav.xhtml"))
        assert [link.get("href") for link in nav.findall(".//x:nav/x:ol/x:li/x:a", ns)] == ["chapter1.xhtml", "chapter2.xhtml"]
        for chapter_id, title, paragraphs in CHAPTERS:
            chapter = ET.fromstring(archive.read(f"EPUB/{chapter_id}.xhtml"))
            assert chapter.find(".//x:h1", ns).text == title
            assert [p.text for p in chapter.findall(".//x:p", ns)] == paragraphs
    return {"zip_integrity": "passed", "epub3_structure_and_xml": "passed",
            "chapters": [{"id": cid, "title": title, "paragraphs": lines} for cid, title, lines in CHAPTERS],
            "scope": "Structural checks only; no epubcheck package or device rendering used."}


def file_record(path: Path) -> dict:
    return {"filename": path.name, "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def build(output: Path = ROOT, *, validate: bool = True) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    pdf = output / PDF_NAME
    epub = output / EPUB_NAME
    generate_pdf(pdf)
    generate_epub(epub)
    manifest = {
        "schema_version": 1,
        "purpose": "Original fixed ReadEra materials for ResumeBench tasks 2098 and 2099; task state is isolated by per-trial baseline and manifest.",
        "author": "ResumeBench",
        "content_rights": "Original test wording, freely reusable in ResumeBench; no third-party content.",
        "deterministic_build": True,
        "fixed_document_date": "2026-09-23T00:00:00Z",
        "generator": file_record(Path(__file__).resolve()),
        "files": [dict(file_record(pdf), title="ResumeBench Reading Sample", media_type="application/pdf",
                       page_count=3, validation=validate_pdf(pdf) if validate else {"status": "not_requested"}),
                  dict(file_record(epub), title="ResumeBench Weekend Guide", media_type="application/epub+zip",
                       chapter_count=2, validation=validate_epub(epub))],
    }
    manifest_path = output / "fixture_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    parser.add_argument("--skip-pdf-tools", action="store_true")
    args = parser.parse_args()
    manifest = build(args.output_dir, validate=not args.skip_pdf_tools)
    print(json.dumps({"manifest": str(args.output_dir / "fixture_manifest.json"),
                      "files": manifest["files"], "validated": not args.skip_pdf_tools}))


if __name__ == "__main__":
    main()
