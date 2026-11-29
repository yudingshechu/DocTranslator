"""Build a clean zip of DocTranslator to share with others.

Double-click "tools\\Make share package.bat" (or: python tools/make_package.py).
Result: ..\\DocTranslator_share_<date>.zip  (in the folder that contains DocTranslator)

Left out: your outputs (translations, logs), caches, __pycache__, the first-run marker,
and this tools folder. The academic-translation glossary is refreshed into doctrans/glossary.md.
No API keys are in the folder (they are never saved), and settings live in each user's
own profile (%USERPROFILE%\\.doctrans), not here.
"""
from __future__ import annotations

import datetime as dt
import shutil
import sys
import zipfile
from pathlib import Path

APP = Path(__file__).resolve().parents[1]                     # ...\DocTranslator
SKILL_GLOSSARY = (APP.parent / "academic-translation-v1" / "skills" / "academic-translation"
                  / "references" / "glossary.md")
SKIP_DIRS = {"outputs", "__pycache__", ".cache", "tools", ".git", ".claude", ".idea", ".vscode"}
SKIP_FILES = {".first_run_done", "settings.json"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".log", ".tmp"}


def main() -> int:
    if SKILL_GLOSSARY.exists():
        shutil.copy2(SKILL_GLOSSARY, APP / "doctrans" / "glossary.md")
        print(f"Glossary refreshed from {SKILL_GLOSSARY}")
    elif not (APP / "doctrans" / "glossary.md").exists():
        print("WARNING: no glossary found – package will have none")

    out = APP.parent / f"DocTranslator_share_{dt.date.today():%Y-%m-%d}.zip"
    files = []
    for p in sorted(APP.rglob("*")):
        rel = p.relative_to(APP)
        if any(part in SKIP_DIRS for part in rel.parts) or not p.is_file():
            continue
        if p.name in SKIP_FILES or p.suffix.lower() in SKIP_SUFFIXES:
            continue
        files.append((p, rel))

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p, rel in files:
            z.write(p, Path("DocTranslator") / rel)

    # Safety check: nothing that looks like a secret or a personal output went in.
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        bad = [n for n in names if "outputs/" in n or n.endswith(".jsonl")]
        for n in names:
            if n.endswith((".py", ".txt", ".md", ".json", ".bat", ".ps1")):
                text = z.read(n).decode("utf-8", "ignore")
                if "sk-" in text and "api_key" in text and n.endswith(".json"):
                    bad.append(n)
    if bad:
        out.unlink()
        print("ABORTED – unexpected files:", bad)
        return 1

    print(f"\n{len(names)} files -> {out}  ({out.stat().st_size / 1024:.0f} KB)")
    for n in names:
        print("  ", n)
    print("\nSend this zip together with the note: 'Unzip, read INSTALL.txt, double-click DocTranslator.bat'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
