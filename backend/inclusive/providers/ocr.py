"""OCRProvider adapters: PaddleOCR (preferred) and Tesseract (fallback). Never fakes output."""
from __future__ import annotations

import io
import os
import shutil
import statistics

from .base import ProviderUnavailable, Status


def group_lines_into_blocks(lines: list[dict]) -> list[dict]:
    """Merge line-level OCR results (text, conf, bbox) into reading-order paragraphs.

    Lines are sorted top-to-bottom, left-to-right; a line joins the current paragraph when the
    vertical gap is under ~1.0 line height and it overlaps horizontally. Used for engines that
    return lines only (PaddleOCR)."""
    lines = [l for l in lines if l["text"].strip()]
    lines.sort(key=lambda l: (l["bbox"][1], l["bbox"][0]))
    blocks: list[dict] = []
    for l in lines:
        h = max(1.0, l["bbox"][3] - l["bbox"][1])
        if blocks:
            b = blocks[-1]
            gap = l["bbox"][1] - b["bbox"][3]
            overlap = min(b["bbox"][2], l["bbox"][2]) - max(b["bbox"][0], l["bbox"][0])
            if gap < h * 1.0 and overlap > 0:
                b["text"] += " " + l["text"].strip()
                b["bbox"] = [min(b["bbox"][0], l["bbox"][0]), b["bbox"][1], max(b["bbox"][2], l["bbox"][2]), max(b["bbox"][3], l["bbox"][3])]
                b["confs"].append(l["conf"]); b["heights"].append(h)
                continue
        blocks.append({"text": l["text"].strip(), "bbox": list(l["bbox"]), "confs": [l["conf"]], "heights": [h]})
    return _finish(blocks)


def _finish(blocks: list[dict]) -> list[dict]:
    if not blocks:
        return []
    med = statistics.median([statistics.mean(b["heights"]) for b in blocks]) or 1.0
    out = []
    for b in blocks:
        h = statistics.mean(b["heights"])
        words = len(b["text"].split())
        out.append({"text": b["text"], "bbox": [round(v, 1) for v in b["bbox"]],
                    "confidence": round(statistics.mean(b["confs"]), 1),
                    "is_heading": bool(h >= med * 1.25 and words <= 14)})
    return out


class OCRProvider:
    name = "ocr"
    engine = ""

    def status(self) -> Status: ...
    def recognize(self, png: bytes) -> list[dict]: ...


class TesseractOCR(OCRProvider):
    engine = "tesseract"

    def status(self) -> Status:
        if not shutil.which(os.environ.get("TESSERACT_CMD", "tesseract")):
            return Status("ocr", "ocr", False, self.engine, "The tesseract program was not found.",
                          "Install Tesseract (Windows: UB-Mannheim installer; Ubuntu: apt install tesseract-ocr) and add it to PATH, or set TESSERACT_CMD.")
        try:
            import pytesseract  # noqa: F401
            from PIL import Image  # noqa: F401
        except ImportError:
            return Status("ocr", "ocr", False, self.engine, "pytesseract or Pillow is not installed.", "pip install pytesseract pillow")
        return Status("ocr", "ocr", True, self.engine)

    def recognize(self, png: bytes) -> list[dict]:
        st = self.status()
        if not st.available:
            raise ProviderUnavailable(st.reason + " " + st.setup)
        import pytesseract
        from PIL import Image
        cmd = os.environ.get("TESSERACT_CMD")
        if cmd:
            pytesseract.pytesseract.tesseract_cmd = cmd
        img = Image.open(io.BytesIO(png))
        d = pytesseract.image_to_data(img, lang=os.environ.get("OCR_LANG", "eng"), output_type=pytesseract.Output.DICT)
        paras: dict[tuple, dict] = {}
        order: list[tuple] = []
        for i, word in enumerate(d["text"]):
            word = (word or "").strip()
            try:
                conf = float(d["conf"][i])
            except ValueError:
                conf = -1
            if not word or conf < 0:
                continue
            key = (d["block_num"][i], d["par_num"][i])
            x, y, w, h = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
            if key not in paras:
                paras[key] = {"words": [], "confs": [], "bbox": [x, y, x + w, y + h], "heights": []}
                order.append(key)
            p = paras[key]
            p["words"].append(word); p["confs"].append(conf); p["heights"].append(h)
            p["bbox"] = [min(p["bbox"][0], x), min(p["bbox"][1], y), max(p["bbox"][2], x + w), max(p["bbox"][3], y + h)]
        blocks = [{"text": " ".join(paras[k]["words"]), "bbox": paras[k]["bbox"], "confs": paras[k]["confs"],
                   "heights": paras[k]["heights"]} for k in order]
        return _finish(blocks)


class PaddleOCRProvider(OCRProvider):
    engine = "paddleocr"
    _model = None

    def status(self) -> Status:
        try:
            import paddleocr  # noqa: F401
        except ImportError:
            return Status("ocr", "ocr", False, self.engine, "PaddleOCR is not installed.",
                          "pip install paddlepaddle paddleocr  (first run downloads detection/recognition weights).")
        return Status("ocr", "ocr", True, self.engine)

    def recognize(self, png: bytes) -> list[dict]:
        st = self.status()
        if not st.available:
            raise ProviderUnavailable(st.reason + " " + st.setup)
        import numpy as np
        from PIL import Image
        from paddleocr import PaddleOCR
        if PaddleOCRProvider._model is None:
            PaddleOCRProvider._model = PaddleOCR(use_angle_cls=True, lang=os.environ.get("OCR_LANG_PADDLE", "en"))
        arr = np.array(Image.open(io.BytesIO(png)).convert("RGB"))
        result = PaddleOCRProvider._model.ocr(arr)
        lines = []
        for page in result or []:
            for item in page or []:
                box, (text, conf) = item[0], item[1]
                xs, ys = [p[0] for p in box], [p[1] for p in box]
                lines.append({"text": text, "conf": float(conf) * 100.0, "bbox": [min(xs), min(ys), max(xs), max(ys)]})
        return group_lines_into_blocks(lines)


def get_ocr() -> OCRProvider:
    """OCR_ENGINE=paddleocr|tesseract (default paddleocr). Falls back to the other if unavailable."""
    want = os.environ.get("OCR_ENGINE", "paddleocr").strip().lower()
    order = [PaddleOCRProvider(), TesseractOCR()] if want != "tesseract" else [TesseractOCR(), PaddleOCRProvider()]
    for p in order:
        if p.status().available:
            return p
    return order[0]  # unavailable; recognize() raises ProviderUnavailable with setup help
