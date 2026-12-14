"""Run Tesseract on every page image: plain text (what a rules parser and the quote check read) and word boxes
(what the demo page uses to highlight the words each answer came from).

    python scripts/ocr.py   -> data/ocr/<doc_id>.p<n>.json
"""

import json
from pathlib import Path

import pytesseract
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    out = ROOT / "data" / "ocr"
    out.mkdir(parents=True, exist_ok=True)
    for f in sorted((ROOT / "data" / "pages").glob("*.png")):
        img = Image.open(f)
        text = pytesseract.image_to_string(img, config="--psm 4")
        d = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT, config="--psm 4")
        words = [
            [
                d["text"][i],
                d["left"][i],
                d["top"][i],
                d["width"][i],
                d["height"][i],
                d["block_num"][i] * 1000 + d["line_num"][i],
            ]
            for i in range(len(d["text"]))
            if d["text"][i].strip()
        ]
        json.dump({"text": text, "words": words}, open(out / (f.stem + ".json"), "w"))
    print("ok")
