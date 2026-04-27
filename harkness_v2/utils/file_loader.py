# utils/file_loader.py — Harkness v2
# Loads deal documents from a directory. Returns list of dicts with
# content, source, and page metadata.

import os
import subprocess
import sys


def ensure_dependencies():
    """Install required packages if missing."""
    deps = {
        "pypdf": "pypdf",
        "python-pptx": "pptx",
        "python-docx": "docx",
    }
    for package, import_name in deps.items():
        try:
            __import__(import_name)
        except ImportError:
            print(f"[SETUP] Installing {package}...")
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", package, "-q",
                 "--break-system-packages"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )


def load_pdf(filepath: str) -> list[dict]:
    """
    Load PDF with 3-tier extraction:
      1. pypdf (fast, works for text-native PDFs)
      2. pymupdf (handles some embedded text pypdf misses)
      3. OCR via pymupdf + tesseract (for image-only / scanned PDFs)
    """
    from pypdf import PdfReader

    basename = os.path.basename(filepath)
    docs = []

    # Tier 1: pypdf
    try:
        reader = PdfReader(filepath)
        for i, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            if text.strip():
                docs.append({
                    "content": text,
                    "source": basename,
                    "page": i + 1,
                })
    except Exception as e:
        print(f"  [WARN] pypdf failed on {basename}: {e}")

    if docs:
        return docs

    # Tier 2: pymupdf text extraction
    try:
        import fitz

        pdf = fitz.open(filepath)
        for i, page in enumerate(pdf):
            text = page.get_text("text") or ""
            if text.strip():
                docs.append({
                    "content": text,
                    "source": basename,
                    "page": i + 1,
                })
        pdf.close()
        if docs:
            print(f"  [FALLBACK] pymupdf text extracted {len(docs)} pages from {basename}")
            return docs
    except ImportError:
        pass
    except Exception as e:
        print(f"  [WARN] pymupdf text failed on {basename}: {e}")

    # Tier 3: OCR via pymupdf page-to-image + tesseract
    try:
        import fitz
        import subprocess
        import tempfile

        pdf = fitz.open(filepath)
        for i, page in enumerate(pdf):
            # Render page to image at 200 DPI
            mat = fitz.Matrix(200 / 72, 200 / 72)
            pix = page.get_pixmap(matrix=mat)
            img_path = os.path.join(tempfile.gettempdir(), f"harkness_ocr_{i}.png")
            pix.save(img_path)

            # Run tesseract OCR
            try:
                result = subprocess.run(
                    ["tesseract", img_path, "stdout", "--psm", "6"],
                    capture_output=True, text=True, timeout=30,
                )
                text = result.stdout.strip()
                if text and len(text) > 20:
                    docs.append({
                        "content": text,
                        "source": basename,
                        "page": i + 1,
                    })
            except (subprocess.TimeoutExpired, FileNotFoundError):
                pass
            finally:
                if os.path.exists(img_path):
                    os.remove(img_path)

        pdf.close()
        if docs:
            print(f"  [OCR] Extracted {len(docs)} pages from {basename}")
    except ImportError:
        print(f"  [WARN] pymupdf not installed — cannot OCR {basename}")
    except Exception as e:
        print(f"  [WARN] OCR failed on {basename}: {e}")

    return docs


def load_pptx(filepath: str) -> list[dict]:
    """Load PowerPoint and return list of slide dicts."""
    from pptx import Presentation

    docs = []
    try:
        prs = Presentation(filepath)
        for i, slide in enumerate(prs.slides):
            texts = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    for para in shape.text_frame.paragraphs:
                        text = para.text.strip()
                        if text:
                            texts.append(text)
            if texts:
                docs.append({
                    "content": "\n".join(texts),
                    "source": os.path.basename(filepath),
                    "page": f"Slide {i + 1}",
                })
    except Exception as e:
        print(f"[WARN] Failed to load PPTX {filepath}: {e}")
    return docs


def load_docx(filepath: str) -> list[dict]:
    """Load Word document and return as single dict."""
    from docx import Document

    docs = []
    try:
        doc = Document(filepath)
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        if paragraphs:
            docs.append({
                "content": "\n".join(paragraphs),
                "source": os.path.basename(filepath),
                "page": "Full Document",
            })
    except Exception as e:
        print(f"[WARN] Failed to load DOCX {filepath}: {e}")
    return docs


def load_text(filepath: str) -> list[dict]:
    """Load plain text or markdown file."""
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
        if content.strip():
            return [{
                "content": content,
                "source": os.path.basename(filepath),
                "page": "Full Document",
            }]
    except Exception as e:
        print(f"[WARN] Failed to load text file {filepath}: {e}")
    return []


def load_excel(filepath: str) -> list[dict]:
    """Load Excel file (.xlsx, .xls) and return each sheet as a dict."""
    import openpyxl

    docs = []
    basename = os.path.basename(filepath)
    try:
        wb = openpyxl.load_workbook(filepath, data_only=True, read_only=True)
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = []
            for row in ws.iter_rows(values_only=True):
                # Convert each cell to string, skip fully empty rows
                cells = [str(c) if c is not None else "" for c in row]
                if any(c.strip() for c in cells):
                    rows.append(" | ".join(cells))
            if rows:
                docs.append({
                    "content": "\n".join(rows),
                    "source": basename,
                    "page": f"Sheet: {sheet_name}",
                })
        wb.close()
    except Exception as e:
        print(f"  [WARN] Failed to load Excel {basename}: {e}")
    return docs


def load_csv(filepath: str) -> list[dict]:
    """Load CSV/TSV file and return as a single dict."""
    import csv

    basename = os.path.basename(filepath)
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            # Detect delimiter
            sample = f.read(2048)
            f.seek(0)
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t|;")
            reader = csv.reader(f, dialect)
            rows = []
            for row in reader:
                line = " | ".join(row)
                if line.strip():
                    rows.append(line)
        if rows:
            return [{
                "content": "\n".join(rows),
                "source": basename,
                "page": "Full File",
            }]
    except Exception as e:
        print(f"  [WARN] Failed to load CSV {basename}: {e}")
    return []


def load_files_from_directory(directory_path: str) -> list[dict]:
    """
    Load all supported files from a directory and all subdirectories.
    Returns list of dicts with keys: content, source, page.
    """
    ensure_dependencies()

    documents = []
    if not os.path.isdir(directory_path):
        print(f"[ERROR] Directory not found: {directory_path}")
        return documents

    loaders = {
        ".pdf": load_pdf,
        ".pptx": load_pptx,
        ".docx": load_docx,
        ".xlsx": load_excel,
        ".xls": load_excel,
        ".csv": load_csv,
        ".tsv": load_csv,
        ".txt": load_text,
        ".md": load_text,
    }

    file_count = 0
    for root, dirs, files in os.walk(directory_path):
        # Skip hidden directories
        dirs[:] = [d for d in dirs if not d.startswith('.')]

        rel_root = os.path.relpath(root, directory_path)
        if rel_root != ".":
            print(f"\n  Scanning: {rel_root}/")

        for filename in sorted(files):
            if filename.startswith('.') or filename.startswith('~'):
                continue

            filepath = os.path.join(root, filename)
            ext = os.path.splitext(filename)[1].lower()
            loader = loaders.get(ext)

            # Build a source name that includes the subfolder path
            if rel_root != ".":
                source_name = f"{rel_root}/{filename}"
            else:
                source_name = filename

            if loader:
                docs = loader(filepath)
                # Override source to include subfolder path
                for doc in docs:
                    doc["source"] = source_name
                documents.extend(docs)
                file_count += 1
                print(f"  [OK] {source_name}: {len(docs)} sections loaded")
            else:
                print(f"  [SKIP] {source_name}: unsupported format")

    print(f"\n  Total: {file_count} files, {len(documents)} sections loaded")
    return documents
