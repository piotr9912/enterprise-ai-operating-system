"""Generate fictional fixtures and extract single-page source evidence."""

import base64
import os
import shutil
import subprocess
from io import BytesIO
from pathlib import Path
from threading import RLock

import pypdfium2 as pdfium
from PIL import Image, ImageOps
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

LOCK = RLock()
LIMIT = 5_000_000
PIXELS = 16_000_000


def demo(kind):
    if kind not in ("invoice", "error", "scan", "orion", "delta"):
        raise ValueError("Nieznany przykład.")
    buf = BytesIO()
    with LOCK:
        c = Canvas(buf, pagesize=(550, 685), invariant=True)

        def label(y, text, x=40, size=15, color="#233844", bold=False):
            c.setFillColor(HexColor(color))
            c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
            c.drawString(x, y, text)

        def line(y):
            c.setStrokeColor(HexColor("#ccd8da"))
            c.line(40, y, 510, y)

        num, company, net, vat, gross = {
            "invoice": (
                "FV-204",
                "Lumen Studio",
                "12000,00",
                "2760,00",
                "14760,00",
            ),
            "scan": ("FV-315", "Delta Office", "5000,00", "1150,00", "6150,00"),
            "orion": ("FV-408", "Orion Design", "8000,00", "1840,00", "9840,00"),
            "delta": ("FV-315", "Delta Office", "5000,00", "1150,00", "6150,00"),
            "error": ("FV-408", "Orion Design", "8000,00", "1840,00", "9940,00"),
        }[kind]
        label(625, "FAKTURA", size=31, bold=True)
        label(630, "DEMO  /  2026", x=387, size=13, color="#176f68", bold=True)
        line(600)
        for i, s in enumerate(
            [
                "Numer: " + num,
                "Data wystawienia: 2026-06-15",
                "Termin platnosci: 2026-07-15",
            ]
        ):
            label(562 - i * 32, s)
        line(466)
        label(428, "Sprzedawca: " + company, bold=True)
        label(395, "Nabywca: North Group")
        line(360)
        label(320, "Uslugi projektowe", size=16)
        label(320, "1 szt.", x=461)
        line(290)
        label(249, "Waluta: PLN")
        label(212, "Netto: " + net)
        label(175, "VAT: " + vat)
        label(121, "Brutto: " + gross, size=22, color="#126960", bold=True)
        line(85)
        label(47, "DANE FIKCYJNE    /    DOKUMENT TESTOWY", size=11, color="#647980")
        c.save()
        if kind == "scan":
            return encoded(render(buf.getvalue())[0], "PNG")
        return buf.getvalue()


def encoded(image, fmt):
    out = BytesIO()
    image.save(out, fmt)
    return out.getvalue()


def render(raw):
    with LOCK:
        doc = pdfium.PdfDocument(raw)
        try:
            if len(doc) != 1:
                raise ValueError("Wybierz jednostronicową fakturę PDF.")
            page = doc[0]
            w, h = page.get_size()
            if min(w, h) < 10 or max(w, h) > 4000:
                raise ValueError("Nietypowy rozmiar strony PDF.")
            text = page.get_textpage().get_text_bounded()
            img = page.render(scale=min(3, 2600 / max(w, h))).to_pil().convert("RGB")
            return img, text
        finally:
            doc.close()


def executable():
    return shutil.which("tesseract") or next(
        (
            str(p)
            for p in (
                Path(os.getenv("ProgramFiles", r"C:\Program Files"))
                / "Tesseract-OCR/tesseract.exe",
                Path(os.getenv("LOCALAPPDATA", "."))
                / "Programs/Tesseract-OCR/tesseract.exe",
            )
            if p.is_file()
        ),
        None,
    )


def ocr(img):
    exe = executable()
    if not exe:
        raise ValueError(
            "Brak Tesseract OCR. Zobacz START_PL.md lub użyj PDF z tekstem."
        )
    try:
        langs = (
            subprocess.run(
                [exe, "--list-langs"], capture_output=True, timeout=8, check=True
            )
            .stdout.decode(errors="replace")
            .splitlines()
        )
        lang = "+".join(s for s in ["pol", "eng"] if s in langs)
        if not lang:
            raise ValueError("Zainstaluj język pol lub eng w Tesseract.")
        output = subprocess.run(
            [exe, "stdin", "stdout", "-l", lang, "--psm", "6"],
            input=encoded(ImageOps.grayscale(img), "PNG"),
            capture_output=True,
            timeout=35,
            check=True,
        )
        return output.stdout.decode("utf8"), "OCR · " + lang
    except (OSError, subprocess.SubprocessError) as err:
        raise ValueError("Błąd OCR. Sprawdź instalację Tesseract i języki.") from err


def extract(raw, force=False):
    if not raw or len(raw) > LIMIT:
        raise ValueError("Wybierz dokument do 5 MB.")
    text = ""
    try:
        if raw.startswith(b"%PDF-"):
            img, text = render(raw)
        else:
            with Image.open(BytesIO(raw), formats=("JPEG", "PNG")) as src:
                if src.width * src.height > PIXELS:
                    raise ValueError("Obraz przekracza 16 megapikseli.")
                img = ImageOps.exif_transpose(src).convert("RGB")
                img.thumbnail((3000, 3000))
    except ValueError:
        raise
    except Exception as err:
        raise ValueError(
            "Nie można odczytać dokumentu. Użyj PDF bez hasła, JPG lub PNG."
        ) from err
    method = "PDF · tekst"
    if force or not text.strip():
        text, method = ocr(img)
    if len(text) > 18000:
        raise ValueError("Za dużo tekstu na stronie.")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    img.thumbnail((1100, 1450))
    preview = base64.b64encode(encoded(img, "JPEG")).decode()
    return lines, method, preview
