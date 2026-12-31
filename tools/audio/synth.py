"""Synthesises every sound of docs/AUDIO_SPEC.md into assets/audio/. Deterministic: same code, same bytes.

    bpython tools/audio/synth.py                          # everything (~2 processes, several minutes)
    bpython tools/audio/synth.py weapons bullets          # whole groups
    bpython tools/audio/synth.py 'weapons/rifle_*' -j1    # single files / globs
"""
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
import fnmatch, importlib, sys, time
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.normpath(os.path.join(HERE, "..", "..", "assets", "audio"))
GROUPS = ["weapons", "explosions", "bullets", "foley", "footsteps", "vehicles", "ambient", "voices", "ui", "music"]


def sounds(group):
    return importlib.import_module(group).SOUNDS


def shortest(group, name):
    """Lower length limit of the contract (kept in check.py)."""
    from check import files
    return files(group)[name][1][0]


def build(key):
    group, name = key.split("/")
    t = time.time()
    x = sounds(group)[name]()
    if group == "music":
        from music import write_ogg
        path = write_ogg(os.path.join(OUT, group, name + ".ogg"), x)
    else:
        from dsp import trim, write_wav
        path = os.path.join(OUT, group, name + ".wav")
        loop = name.endswith("_loop")
        write_wav(path, x if loop else trim(x, shortest(group, name)), loop)
    return key, len(x) / 44100.0, os.path.getsize(path), time.time() - t


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")] or GROUPS
    jobs = int(next((a[2:] for a in sys.argv[1:] if a.startswith("-j")), "2"))
    keys = []
    for a in args:
        g = a.split("/")[0]
        keys += ["%s/%s" % (g, n) for n in sounds(g) if "/" not in a or fnmatch.fnmatch(n, a.split("/", 1)[1])]
    keys = list(dict.fromkeys(keys))
    t = time.time()
    tot = 0
    run = map(build, keys) if jobs <= 1 or len(keys) < 3 else ProcessPoolExecutor(jobs).map(build, keys, chunksize=1 if len(keys) < 40 else 2)
    for k, dur, size, sec in run:
        tot += size
        if "-v" in sys.argv:
            print("%-34s %6.2f s %7.1f kB  %5.2f s cpu" % (k, dur, size / 1e3, sec))
    print("%d files, %.1f MB, %.1f s" % (len(keys), tot / 1e6, time.time() - t))


if __name__ == "__main__":
    main()
