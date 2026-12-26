#!/usr/bin/env python3
"""Parse TXT, Markdown, or PDF into page- and paragraph-addressable JSON."""

import argparse
import hashlib
import json
import re
from pathlib import Path

PAGE_MARKER = re.compile(r"^\s*(?:\[PAGE\s+(\d+)\]|---\s*PAGE\s+(\d+)\s*---)\s*$", re.I)
HEADING = re.compile(r"^(?:#{1,6}\s+.+|\d+(?:\.\d+)*\s+\S.{0,120})$")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def paragraphs_for_page(doc_id, page, text):
    results = []
    buffer = []
    section = "Unsectioned"
    counter = 0

    def flush():
        nonlocal counter, buffer
        content = " ".join(part.strip() for part in buffer if part.strip()).strip()
        buffer = []
        if not content:
            return
        counter += 1
        results.append({
            "paragraph_id": f"{doc_id}:p{page:04d}:para{counter:03d}",
            "page": page,
            "section": section,
            "kind": "text",
            "text": content,
        })

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            flush()
            continue
        if HEADING.match(line) and len(line) <= 140:
            flush()
            section = re.sub(r"^#{1,6}\s+", "", line).strip()
            counter += 1
            results.append({
                "paragraph_id": f"{doc_id}:p{page:04d}:para{counter:03d}",
                "page": page,
                "section": section,
                "kind": "heading",
                "text": section,
            })
        else:
            buffer.append(line)
    flush()
    return results


def parse_text_pages(text):
    pages = {}
    current_page = 1
    buffer = []

    def flush_page():
        nonlocal buffer
        content = "\n".join(buffer).strip()
        if content:
            pages[current_page] = content
        buffer = []

    for raw_line in text.splitlines():
        if "\f" in raw_line:
            pieces = raw_line.split("\f")
            for index, piece in enumerate(pieces):
                if index:
                    flush_page()
                    current_page += 1
                if piece:
                    buffer.append(piece)
            continue
        match = PAGE_MARKER.match(raw_line)
        if match:
            flush_page()
            current_page = int(match.group(1) or match.group(2))
        else:
            buffer.append(raw_line)
    flush_page()
    return pages


def parse_pdf_pages(path):
    try:
        import fitz
        with fitz.open(str(path)) as document:
            return {index + 1: page.get_text("text") for index, page in enumerate(document)}
    except ImportError:
        pass
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        return {index + 1: page.extract_text() or "" for index, page in enumerate(reader.pages)}
    except ImportError as exc:
        raise RuntimeError(
            "PDF parsing requires an installed PyMuPDF (fitz) or pypdf package; "
            "TXT and Markdown require no third-party package."
        ) from exc


def parse_document(path, doc_id, title=None):
    source_path = Path(path).resolve()
    raw = source_path.read_bytes()
    suffix = source_path.suffix.lower()
    if suffix == ".pdf":
        pages = parse_pdf_pages(source_path)
    elif suffix in {".txt", ".md", ".markdown"}:
        pages = parse_text_pages(raw.decode("utf-8-sig"))
    else:
        raise ValueError(f"Unsupported input type: {suffix}; use .txt, .md, or .pdf")

    paragraphs = []
    for page in sorted(pages):
        paragraphs.extend(paragraphs_for_page(doc_id, page, pages[page]))
    if not paragraphs:
        raise ValueError("No text paragraphs were extracted")
    return {
        "schema_version": "1.0",
        "doc_id": doc_id,
        "title": title or source_path.stem,
        "source_path": str(source_path),
        "source_sha256": sha256_bytes(raw),
        "paragraphs": paragraphs,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Input .txt, .md, or .pdf file")
    parser.add_argument("--doc-id", required=True, help="Stable document identifier")
    parser.add_argument("--title", help="Document title")
    parser.add_argument("--output", required=True, help="Output source JSON")
    args = parser.parse_args()

    document = parse_document(args.input, args.doc_id, args.title)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    pages = sorted({item["page"] for item in document["paragraphs"]})
    print(json.dumps({
        "output": str(output.resolve()),
        "doc_id": args.doc_id,
        "pages": len(pages),
        "paragraphs": len(document["paragraphs"]),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
