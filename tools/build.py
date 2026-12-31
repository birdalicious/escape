#!/usr/bin/env python3
"""Exports the finished game and packs it.

    python3 tools/build.py [OUT] [--only=windows,linux,project]        OUT: default ../builds

Needs Godot 4.7.2 (GODOT=/path/to/godot when it is not on the PATH) with its export templates
(in the editor: Editor > Manage Export Templates). Works the same on Windows, macOS and Linux.
Leaves OUT/windows/, OUT/linux/ (ready to play) and one zip each; "project" zips the source folder."""
import os, shutil, subprocess, sys, zipfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
args = [a for a in sys.argv[1:] if not a.startswith("--")]
only = next((a[7:].split(",") for a in sys.argv[1:] if a.startswith("--only=")), ["windows", "linux", "project"])
OUT = os.path.abspath(args[0]) if args else os.path.join(os.path.dirname(ROOT), "builds")
GODOT = os.environ.get("GODOT") or shutil.which("godot") or shutil.which("godot4")
GAMES = {"windows": ("Windows", "ArmouredAssault.exe"), "linux": ("Linux", "ArmouredAssault.x86_64")}
SKIP = {".godot", "__pycache__", ".git", "builds"}


def export(kind):
    preset, exe = GAMES[kind]; d = os.path.join(OUT, kind); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    r = subprocess.run([GODOT, "--headless", "--path", ROOT, "--export-release", preset, os.path.join(d, exe)], capture_output=True, text=True)
    pck = os.path.join(d, "ArmouredAssault.pck")
    if not os.path.exists(os.path.join(d, exe)) or not os.path.exists(pck):
        raise SystemExit(f"{kind}: nothing came out. Are the export templates installed?\n" + (r.stdout + r.stderr)[-2000:])
    with open(os.path.join(ROOT, "README.md"), encoding="utf8") as f: text = f.read().replace("`docs/ARMA_IMPORT.md`", "`ARMA_IMPORT.txt`")
    with open(os.path.join(d, "README.txt"), "w", encoding="utf8") as f: f.write(text)
    shutil.copy(os.path.join(ROOT, "docs/ARMA_IMPORT.md"), os.path.join(d, "ARMA_IMPORT.txt")); shutil.copy(os.path.join(ROOT, "docs/LICENSES.txt"), d)


def pack(name, folder, inside):
    path = os.path.join(OUT, name)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for base, dirs, files in os.walk(folder):
            dirs[:] = sorted(d for d in dirs if d not in SKIP)
            for f in sorted(files):
                if f.endswith((".nbi", ".nbc")): continue
                p = os.path.join(base, f); info = zipfile.ZipInfo.from_file(p, os.path.join(inside, os.path.relpath(p, folder)))
                info.compress_type = zipfile.ZIP_DEFLATED
                if f.endswith((".x86_64", ".sh")): info.external_attr = 0o755 << 16          # stays executable on Linux
                with open(p, "rb") as src, z.open(info, "w") as dst: shutil.copyfileobj(src, dst, 1 << 20)
    print(f"{path}  {os.path.getsize(path) / 1e6:.0f} MB")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True); kinds = [k for k in only if k in GAMES]
    if kinds and not GODOT: raise SystemExit("Godot 4.7 not found. Set GODOT=/path/to/godot")
    for k in kinds: export(k)                                       # one after the other: both write into .godot
    jobs = [(f"ArmouredAssault-{GAMES[k][0]}.zip", os.path.join(OUT, k), "Armoured Assault") for k in kinds]
    if "project" in only: jobs.append(("ArmouredAssault-Godot-project.zip", ROOT, "Godot/armoured assault"))
    with ThreadPoolExecutor(3) as ex: list(ex.map(lambda j: pack(*j), jobs))
