"""Inspect this machine BEFORE downloading any model, and recommend practical sizes (spec section 44).

    python tools/check_hardware.py

It only reads hardware facts and prints suggested environment variables. It downloads nothing."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path


def ram_gb() -> float | None:
    try:
        import psutil
        return psutil.virtual_memory().total / 2**30
    except ImportError:
        pass
    try:
        if sys.platform.startswith("linux"):
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemTotal"):
                    return int(line.split()[1]) / 2**20
        if sys.platform == "win32":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("m", ctypes.c_ulong), ("total", ctypes.c_ulonglong)] + [(f"x{i}", ctypes.c_ulonglong) for i in range(5)]
            s = MS(); s.l = ctypes.sizeof(MS); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
            return s.total / 2**30
        if sys.platform == "darwin":
            return int(subprocess.check_output(["sysctl", "-n", "hw.memsize"])) / 2**30
    except Exception:
        pass
    return None


def gpus() -> list[dict]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    try:
        out = subprocess.check_output([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], text=True, timeout=10)
        return [{"name": n.strip(), "vram_gb": int(float(v)) / 1024} for n, v in (l.split(",") for l in out.strip().splitlines())]
    except Exception:
        return []


def recommend(ram: float | None, gpu_list: list[dict], disk_free: float) -> dict:
    vram = max((g["vram_gb"] for g in gpu_list), default=0.0)
    rec = {"notes": []}
    if vram >= 24:
        rec.update(VISION_MODEL="qwen3-vl:8b", LLM_MODEL="qwen2.5:14b-instruct", tier="large GPU")
    elif vram >= 10:
        rec.update(VISION_MODEL="qwen2.5vl:7b", LLM_MODEL="qwen2.5:7b-instruct", tier="mid GPU")
    elif vram >= 6:
        rec.update(VISION_MODEL="qwen2.5vl:3b", LLM_MODEL="qwen2.5:3b-instruct", tier="small GPU")
    elif (ram or 0) >= 16:
        rec.update(VISION_MODEL="qwen2.5vl:3b", LLM_MODEL="qwen2.5:3b-instruct", tier="CPU only, 16 GB+ RAM (slow but workable)")
        rec["notes"].append("On CPU a 3B vision model can take a minute per figure. Leave VISION_MODEL unset to send figures to human review instead.")
    else:
        rec.update(tier="CPU only, limited RAM")
        rec["notes"].append("Do not load a vision or 7B text model. Leave VISION_MODEL and LLM_MODEL unset: the app stays fully usable with OCR, rules, SymPy and extractive tutoring.")
    rec["EMBEDDING_MODEL"] = "BAAI/bge-small-en-v1.5" if (ram or 0) >= 6 else ""
    rec["STT_MODEL"] = "small.en" if (vram >= 4 or (ram or 0) >= 16) else "base.en" if (ram or 0) >= 6 else "tiny.en"
    rec["OCR_ENGINE"] = "paddleocr" if (ram or 0) >= 6 else "tesseract"
    need = {"VISION_MODEL": 2 if "3b" in rec.get("VISION_MODEL", "") else 6 if rec.get("VISION_MODEL") else 0}
    rec["approx_download_gb"] = round(sum([need["VISION_MODEL"], 2 if "3b" in rec.get("LLM_MODEL", "") else 5 if rec.get("LLM_MODEL") else 0, 0.15 if rec["EMBEDDING_MODEL"] else 0, 0.5]), 1)
    if disk_free < rec["approx_download_gb"] * 1.5:
        rec["notes"].append(f"Free disk ({disk_free:.0f} GB) is tight for ~{rec['approx_download_gb']} GB of models. Install them one at a time.")
    return rec


def main():
    ram, g = ram_gb(), gpus()
    free = shutil.disk_usage(Path(__file__).resolve().parents[2]).free / 2**30
    print(f"CPU:   {platform.processor() or platform.machine()} ({os.cpu_count()} logical cores)")
    print(f"RAM:   {'unknown' if ram is None else f'{ram:.1f} GB'}")
    print("GPU:   " + ("; ".join(f"{x['name']} ({x['vram_gb']:.0f} GB VRAM)" for x in g) if g else "none detected (nvidia-smi not found)"))
    print(f"Disk:  {free:.0f} GB free")
    r = recommend(ram, g, free)
    print(f"\nTier: {r.pop('tier')}")
    gb = r.pop("approx_download_gb"); notes = r.pop("notes")
    print("Suggested .env lines (all optional; the app works without them):")
    for k, v in r.items():
        print(f"  {k}={v}" if v else f"  # {k}= (leave unset)")
    print(f"Approximate total download if you install everything suggested: ~{gb} GB")
    for n in notes:
        print("Note:", n)
    if sys.platform != "darwin" and not g:
        print("Note: Tesseract OCR (small, CPU) is a good default when no GPU is present: OCR_ENGINE=tesseract.")


if __name__ == "__main__":
    main()
