"""Check local English and Hindi OCR on generated raster and mixed pages."""

from __future__ import annotations

import argparse
import unicodedata
from pathlib import Path

import pymupdf


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tessdata", type=Path)
    args = parser.parse_args()
    tessdata = args.tessdata.resolve()
    for language in ("eng", "hin"):
        if not (tessdata / f"{language}.traineddata").is_file():
            parser.error(f"Missing local OCR data for {language} in {tessdata}")

    sample = "Wind loads for buildings. Minimum cover is 25 mm."
    hindi = "भवनों पर पवन भार।"
    with pymupdf.open() as source, pymupdf.open() as tender:
        original = source.new_page(width=420, height=160)
        space, _ = original.insert_htmlbox(
            pymupdf.Rect(16, 16, 404, 140),
            f"<p>{sample}</p><p>{hindi}</p>",
            css="p { font-size: 18pt; }",
        )
        if space < 0:
            raise RuntimeError("The OCR test sample did not fit its page")
        raster = original.get_pixmap(dpi=150)
        tender.new_page(width=420, height=160).insert_image(original.rect, pixmap=raster)
        mixed = tender.new_page(width=420, height=200)
        mixed.insert_text((16, 20), "Native heading")
        mixed.insert_image(pymupdf.Rect(0, 40, 420, 200), pixmap=raster)

        for i, page in enumerate(tender, 1):
            native = page.get_text()
            if sample in native or hindi in native:
                raise RuntimeError(f"Page {i} unexpectedly has a searchable raster layer")
            result = page.get_textpage_ocr(
                language="eng+hin", dpi=250, full=i == 1, tessdata=str(tessdata)
            )
            recognized = unicodedata.normalize("NFC", page.get_text(textpage=result))
            compact = "".join(recognized.split())
            expected = (sample, hindi) + (("Native heading",) if i == 2 else ())
            if any("".join(term.split()) not in compact for term in expected):
                raise RuntimeError(f"OCR diverged on page {i}: {ascii(recognized)}")
            print(f"Page {i}: verified English, Hindi and 25 mm")


if __name__ == "__main__":
    main()
