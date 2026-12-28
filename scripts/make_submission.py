"""Packs the single ZIP that Unstop asks for.   python scripts/make_submission.py"""
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "FeelTheCode_EnCode2027_Round1.zip"
NEEDED = {
    "links.txt": ROOT / "submission" / "links.txt",
    "presentation.pdf": ROOT / "docs" / "presentation.pdf",
    "report.pdf": ROOT / "docs" / "report.pdf",
    "demo.mp4": ROOT / "submission" / "demo.mp4",
}


def main():
    problems = [f"missing: {p.relative_to(ROOT)}" for p in NEEDED.values() if not p.exists()]
    links = NEEDED["links.txt"].read_text(encoding="utf-8-sig") if NEEDED["links.txt"].exists() else ""
    if "PASTE_" in links:
        problems.append("submission/links.txt still has a PASTE_ placeholder")
    elif len(re.findall(r"https://\S+", links)) < 2:
        problems.append("submission/links.txt needs both https links")
    if problems:
        sys.exit("Not packed yet:\n  " + "\n  ".join(problems))
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for name, path in NEEDED.items():
            z.write(path, name)
    print(f"Created {OUT.name} ({OUT.stat().st_size / 1e6:.1f} MB). Open both links once before uploading.")


if __name__ == "__main__":
    main()
