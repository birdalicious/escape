"""Verifies assets/audio/ against docs/AUDIO_SPEC.md: every file there, sane, seamless, right length, variants different, classes in order.

    bpython tools/audio/check.py                 # everything, exit code 1 if anything fails
    bpython tools/audio/check.py weapons ui -v   # some groups, with a line per file
"""
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
import glob, itertools, re, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy.linalg import solve_toeplitz
from dsp import SR, db, hp, kweight, ns, read_wav, signal
from analysis import ROOT, above, centroid, crest, decay, distance, load, pitch

GUNS = "pistol smg rifle_545 rifle_556 rifle_762s rifle_762 sniper_338 shotgun hmg_50 autocannon_23 autocannon_30 cannon_120 howitzer_155 mortar_82 ugl_40 rocket_launch missile_launch".split()
S = lambda text: {k: (float(a), float(b)) for k, a, b in re.findall(r"(\S+) ([\d.]+)-([\d.]+)", text)}
# name (x3 = variants 1..3) -> allowed seconds
SPEC = {
    "weapons": {**{g + "_close:3": (.3, .7) for g in GUNS}, **{g + "_mid:2": (.8, 1.2) for g in GUNS}, **{g + "_far:2": (1.5, 3.0) for g in GUNS},
                **S("suppressed_close:3 0.15-0.7 minigun_loop 0.4-6 gau_loop 0.4-6 gau_far 1.5-6 rocket_motor_loop 1-10 missile_motor_loop 1-10 shell_incoming:2 2.48-2.52")},
    "explosions": S("frag_close:2 0.8-3 frag_far 1.5-4 he_med_close:3 1-4 he_med_mid 1-4 he_med_far 2-5 he_big_close:2 1.5-5 he_big_mid 1.5-5 he_big_far 4-5 vehicle_explode:2 1.5-6 "
                    "cookoff:2 1-6 debris:3 1-5 flashbang 0.5-4"),
    "bullets": S("crack:6 0.06-0.12 whiz:4 0.15-0.9 flyby_big:2 0.4-2 ricochet:6 0.3-1.6 hit_dirt:3 0.1-1 hit_concrete:3 0.1-1 hit_wood:3 0.1-1 hit_metal:3 0.1-1.2 hit_armor:3 0.2-2 "
                 "hit_glass:2 0.2-1.5 hit_blob:4 0.1-0.7 hit_water:2 0.2-1.2 hit_sand:2 0.1-1"),
    "foley": S("mag_out 0.1-1 mag_in 0.1-1 bolt:2 0.1-1 slide 0.1-1 bolt_action 0.4-1.6 pump 0.2-1 shell_insert:2 0.1-0.6 belt_reload 0.8-4 launcher_reload 0.8-4 dryfire 0.03-0.4 firemode 0.03-0.3 "
               "ads_in 0.1-0.6 ads_out 0.1-0.6 grenade_pin 0.1-1 throw 0.2-1 grenade_bounce:2 0.1-1.2 smoke_loop 1-10 knife 0.15-1 rustle:4 0.2-1.2 drop_item 0.2-1.5 pickup 0.15-1 zip 0.3-1.5 "
               "bandage 0.8-4 tourniquet 0.8-3 injection 0.3-2 bodyfall:2 0.3-1.6 vault 0.3-1.5 ladder:2 0.15-1 door_wood_open 0.4-2 door_wood_close 0.3-2 door_metal_open 0.4-2.5 "
               "door_metal_close 0.3-2.5 cell_door 0.8-4 gate_loop 1-10 crate_open 0.4-2.5 fence_cut 0.2-1.5 keys 0.4-2 parachute_open 0.6-3"),
    "footsteps": S("grass:4 0.1-0.8 dirt:4 0.1-0.8 gravel:4 0.1-0.8 concrete:4 0.1-0.8 wood:4 0.1-0.8 metal:4 0.1-1 water:3 0.2-1.2 crawl:3 0.2-1.5 land:2 0.2-1"),
    "vehicles": {**{k + "_loop": (.3, 20) for k in "car_idle car_high truck_idle truck_high apc_idle apc_high tank_idle tank_high turbine_tank quad_idle quad_high tracks tyres_road tyres_dirt skid turret "
                    "scrape rotor_light rotor_heavy rotor_far heli_turbine heli_alarm jet_idle jet_power jet_far prop_idle prop_high stall_warning lock_on locking horn_car horn_truck missile_warn".split()},
                 **S("autoload 0.8-7 starter:2 0.6-3 engine_stop 0.6-3 horn_car 0.3-2 horn_truck 0.4-3 door:2 0.2-1.5 hatch 0.3-2 crash:3 0.5-4 splash 0.6-4 heli_start 4-25 jet_flyby:2 4.98-5.02 flares 0.4-4")},
    "ambient": S("wind_loop 6-40 wind_trees_loop 6-40 birds_loop 20-60 crickets_loop 4-40 owl 1-8 sea_loop 8-60 fire_loop 4-30 rain_loop 4-30 distant_war:4 3-12 alarm_loop 1-12 radio_static_loop 2-20 "
                 "generator_loop 0.5-10 flies_loop 3-20"),
    "voices": {**{f + "_" + k: v for f in "abc" for k, v in S("alert:4 0.35-1.1 contact:4 0.6-1.6 hurt:4 0.25-0.8 death:4 1-2.6 suppressed:3 0.6-1.8 reload:2 0.5-1.3 grenade:2 0.6-1.5 move:3 0.5-1.3 "
                                                              "idle:5 0.9-3 laugh:2 0.7-1.8 yes:3 0.25-0.8 no:2 0.3-1 celebrate:2 0.7-1.9").items()}, "radio:8": (1.2, 3.5)},
    "ui": S("click 0.02-0.3 hover 0.02-0.2 back 0.03-0.4 error 0.1-0.8 wheel_open 0.1-0.6 wheel_tick 0.02-0.15 wheel_select 0.05-0.6 map_open 0.3-1.5 map_close 0.2-1.2 marker 0.1-0.8 task_new 0.4-3 "
            "task_done 0.6-4 task_fail 0.6-4 heat_up 0.8-4 radio_beep 0.08-0.8 heartbeat_loop 0.6-8 tinnitus 5.98-6.02 breath_loop 1.5-10 breath_hold 0.2-1.5 breath_release 0.4-2.5 low_ammo 0.08-1 spawn 0.3-2"),
    "music": S("menu 70-100 escape 89.5-90.5 victory 11.5-12.5 defeat 7.5-8.5"),
}
QUIET_START = {"distant_war", "jet_flyby", "shell_incoming", "heli_start", "missile_launch", "rocket_launch"}    # may fade in slowly


def files(group):
    out = {}
    for k, rng_ in SPEC[group].items():
        base, _, n = k.partition(":")
        for name in ([base] if not n else ["%s_%d" % (base, i + 1) for i in range(int(n))]):
            out[name] = (base, rng_)
    return out


def spec_names():
    """All concrete names in backticks in the contract (families and <cls> patterns are covered by SPEC itself)."""
    txt = open(os.path.join(ROOT, "..", "..", "docs", "AUDIO_SPEC.md")).read()
    got = {}
    for grp, body in re.findall(r"\*\*(\w+)/\*\*(.*?)(?=\n\*\*\w+/\*\*|\Z)", txt, re.S):
        for tok in re.findall(r"`([^`]+)`", body):
            if re.search(r"[<>/ ]", tok) or tok in ("a", "b", "c") or tok.endswith(".wav"):
                continue
            tok = tok.replace(".ogg", "")
            m = re.match(r"^(.*_)(\d+)\.\.(\d+)$", tok)
            names = ["%s%d" % (m[1], i) for i in range(int(m[2]), int(m[3]) + 1)] if m else [tok]
            if grp == "voices" and not tok.startswith("radio"):
                names = [f + "_" + n for f in "abc" for n in names]
            got.setdefault(grp, set()).update(names)
    return got


def frames_db(x, m):
    k = len(x) // m
    return 10 * np.log10(np.mean(x[:k * m].reshape(k, m) ** 2, 1) + 1e-14)


def spectrum24(x):
    p = np.abs(np.fft.rfft(x * np.hanning(len(x)), max(4096, len(x)))) ** 2
    f = np.fft.rfftfreq(max(4096, len(x)), 1 / SR)
    e = np.geomspace(60, 15000, 25)
    i = np.searchsorted(f, e)
    c = np.r_[0, np.cumsum(p)]
    return 10 * np.log10((c[np.maximum(i[1:], i[:-1] + 1)] - c[i[:-1]]) / np.maximum(i[1:] - i[:-1], 1) + 1e-13)


def surprise(x, order=32, w=8):
    """Predict each sample from the 32 before it (linear prediction, wrapping round the loop). How surprising are the first 8 samples
    after the joint, as a rank 0..1 among all positions of the loop? Natural seams score anywhere, spliced ones close to 1."""
    n = len(x)
    ac = np.fft.irfft(np.abs(np.fft.rfft(x)) ** 2)[:order + 1]
    ac[0] *= 1 + 1e-7
    a = np.r_[1, -solve_toeplitz(ac[:-1], ac[1:])]
    e = signal.lfilter(a, 1, np.r_[x[-order:], x, x[:w]])[order:] ** 2
    c = np.cumsum(np.r_[0, e])
    e = (c[w:] - c[:-w])[:n]
    return float((e < e[0]).mean())


def seam(x, bad, music=False):
    """Play the loop twice: does anything at the joint stand out against the rest of the loop?"""
    n = len(x)
    info = [0.0 if music else surprise(x)]                                            # music starts with an attack on the first beat
    if info[0] > .999:
        bad.append("splice at the seam (more surprising than %.2f %% of the loop)" % (100 * info[0]))
    y = np.concatenate([x[-ns(.02):], x[:ns(.02)]])
    j = ns(.02)                                                                       # y[j-1] = last, y[j] = first sample
    for order, what in ((1, "value"), (2, "slope"), (3, "curvature")):
        d = np.abs(np.diff(y, order))
        at = d[j - order:j].max()                                                     # differences that straddle the joint
        ref = np.abs(np.diff(x, order))
        info.append(at / (np.percentile(ref, 99.5) + 1e-9))
        if at > 1.6 * np.percentile(ref, 99.9) + 2.5 / 32767 * 2 ** order:
            bad.append("seam %s step %.4f vs p99.9 %.4f" % (what, at, np.percentile(ref, 99.9)))
    w = min(ns(.12), n // 6)
    k = max(8, min(60, n // w))                                                       # adjacent windows elsewhere set the yardstick
    pos = np.linspace(w, n - 2 * w, k).astype(int)
    typ = np.array([np.abs(np.maximum(spectrum24(x[p:p + w]), m0) - np.maximum(spectrum24(x[p - w:p]), m0)).mean() for p in pos
                    for m0 in [spectrum24(x[p - w:p]).max() - 50]])
    a, b = spectrum24(x[-w:]), spectrum24(x[:w])
    m0 = max(a.max(), b.max()) - 50
    dd = np.abs(np.maximum(a, m0) - np.maximum(b, m0)).mean()
    info.append(dd)
    if dd > max(np.percentile(typ, 97) * 1.25, np.median(typ) + 2.5):
        bad.append("seam spectrum differs %.1f dB (typical %.1f, p97 %.1f)" % (dd, np.median(typ), np.percentile(typ, 97)))
    return info


def one(job):
    """-> (key, problems, metrics)"""
    group, name, base, (lo, hi) = job
    ext = "ogg" if group == "music" else "wav"
    path = os.path.join(ROOT, group, name + "." + ext)
    if not os.path.exists(path):
        return group + "/" + name, ["MISSING"], None
    bad = []
    loop = name.endswith("_loop")
    if ext == "wav":
        x, info = read_wav(path)
        if (info["channels"], info["sr"], info["bits"], info["pcm"]) != (1, SR, 16, True):
            bad.append("format %r" % info)
        if loop and info["loop"] != (0, len(x)):
            bad.append("loop chunk %r, expected (0, %d)" % (info["loop"], len(x)))
        if not loop and info["loop"]:
            bad.append("one-shot carries a loop chunk")
        chans = [x]
    else:
        head = open(path, "rb").read(200)
        i = head.find(b"\x01vorbis")
        if i < 0 or (head[i + 11], int.from_bytes(head[i + 12:i + 16], "little")) != (2, SR):
            bad.append("not 44.1 kHz stereo Vorbis")
        x2 = load(path)[0]
        chans = [x2[:, 0], x2[:, 1]]
        x = x2.mean(1)
        loop = name in ("menu", "escape")
    n = len(x)
    sec = n / SR
    if not lo - 1e-3 <= sec <= hi + 1e-3:
        bad.append("length %.3f s outside %.2f-%.2f" % (sec, lo, hi))
    pk = max(np.abs(c).max() for c in chans)
    if db(pk) > -.95:
        bad.append("peak %.2f dBFS" % db(pk))
    if not loop and group != "music" and db(pk) < -1.15:
        bad.append("transient peak only %.2f dBFS" % db(pk))
    if loop and db(pk) < -16:
        bad.append("loop very quiet, peak %.1f dBFS" % db(pk))
    top = np.abs(x) > .995 * np.abs(x).max()
    run = max((len(list(g)) for v, g in itertools.groupby(top[np.argmax(top) - 50 if np.argmax(top) > 50 else 0:][:200000]) if v), default=0)
    if run > max(12, 3 * SR / max(60.0, centroid(x) * 8)):
        bad.append("flat-topped for %d samples" % run)
    rms = np.sqrt(np.mean(x * x))
    if abs(x.mean()) > max(2e-4, .01 * rms):
        bad.append("DC %.5f" % x.mean())
    lv = -0.691 + 10 * np.log10(sum(np.mean(kweight(c) ** 2) for c in chans) + 1e-15)
    e = frames_db(x, ns(.005))
    if loop:
        hole = frames_db(x, ns(.05)).min()
        if group != "music" and hole < -72 and base not in ("birds_loop", "crickets_loop", "lock_on_loop", "locking_loop", "missile_warn_loop", "heli_alarm_loop", "stall_warning_loop", "breath_loop", "heartbeat_loop"):
            bad.append("hole of %.0f dBFS inside the loop" % hole)
        s = seam(x, bad, group == "music")
    else:
        s = None
        on = np.argmax(e > e.max() - 40) * .005
        if on > (.03 if base not in QUIET_START and group != "music" else .8):
            bad.append("starts late: %.0f ms of silence" % (1e3 * on))
        if abs(x[0]) > (.004 if group != "music" else .03) or abs(x[-1]) > .004:
            bad.append("starts / ends at %.4f / %.4f" % (x[0], x[-1]))
        tail = np.abs(np.diff(x[-ns(.004):])).max()
        if tail > .02 or db(np.sqrt(np.mean(x[-ns(.004):] ** 2))) > -46:
            bad.append("ends abruptly (last 4 ms %.0f dBFS)" % db(np.sqrt(np.mean(x[-ns(.004):] ** 2))))
        dead = (len(e) - 1 - np.max(np.nonzero(e > max(e.max() - 72, -84))[0])) * .005
        if dead > .35:
            bad.append("%.2f s of silence at the end" % dead)
    m = dict(sec=sec, kb=os.path.getsize(path) / 1e3, peak=db(pk), lufs=lv, cen=centroid(x), d30=decay(x, 30) * 1e3, crest=crest(x), hi=above(x, 1000), seam=s)
    return group + "/" + name, bad, m


def pair(job):
    group, a, b = job
    x, y = (read_wav(os.path.join(ROOT, group, k + ".wav"))[0] for k in (a, b))
    n = min(len(x), len(y))
    c = signal.fftconvolve(x[:n], y[:n][::-1])
    return group, a, b, distance(x, y), float(np.abs(c).max() / (np.linalg.norm(x) * np.linalg.norm(y)))


def ordering(res, fail):
    """The physics ladder: bigger calibre = darker and longer; every step of distance = darker and longer."""
    med = lambda n, k: float(np.median([m[k] for q, m in res.items() if re.match(r"weapons/%s_\d$" % n, q) and m]))
    print("\n%-15s| close  cen  d30 crest | mid  cen  d30 | far  cen   d30  >1 kHz" % "weapon")
    tab = {}
    for g in GUNS:
        tab[g] = [med(g + "_close", "cen"), med(g + "_close", "d30"), med(g + "_close", "crest"), med(g + "_mid", "cen"), med(g + "_mid", "d30"), med(g + "_far", "cen"), med(g + "_far", "d30"), med(g + "_far", "hi")]
        t = tab[g]
        print("%-15s|    %6.0f %4.0f %5.1f | %8.0f %4.0f | %8.0f %5.0f %6.1f dB" % (g, *t))
        if not (t[0] > 1.25 * t[3] and t[3] > 1.15 * t[5]):
            fail.append("weapons/%s: distance layers do not darken" % g)
        if t[7] > -24:
            fail.append("weapons/%s_far: %.1f dB above 1 kHz" % (g, t[7]))
    ladder = "pistol smg rifle_545 rifle_556 rifle_762s rifle_762 sniper_338 hmg_50 autocannon_23 autocannon_30 cannon_120 howitzer_155".split()
    for i, k, sign, tol in ((0, "close centroid", -1, 1.03), (1, "close decay", 1, 1.12), (3, "mid centroid", -1, 1.05), (5, "far centroid", -1, 1.06)):
        for a, b in zip(ladder, ladder[1:]):
            u, v = tab[a][i], tab[b][i]
            if (v > u * tol) if sign < 0 else (v < u / tol):
                fail.append("weapons: %s of %s (%.0f) and %s (%.0f) out of order" % (k, a, u, b, v))


def families(fail):
    """Median f0 of the three voices and the liveliness of shouts against mumbling."""
    f = {}
    for fam in "abc":
        for emo, n in (("contact", 4), ("idle", 5), ("yes", 3), ("alert", 4)):
            v = []
            for i in range(1, n + 1):
                _, f0, c = pitch(read_wav(os.path.join(ROOT, "voices", "%s_%s_%d.wav" % (fam, emo, i)))[0], 60, 900)
                v += list(f0[(c > .6) & np.isfinite(f0)])
            f[fam, emo] = float(np.median(v))
    print("\nvoice f0 (Hz, median)  " + "   ".join("%s: contact %.0f alert %.0f yes %.0f idle %.0f" % (k, f[k, "contact"], f[k, "alert"], f[k, "yes"], f[k, "idle"]) for k in "abc"))
    for e in ("contact", "idle", "yes", "alert"):
        if not f["a", e] > 1.3 * f["b", e] > 1.3 * 1.3 * f["c", e]:
            fail.append("voices: families not separated in %s" % e)
    for k in "abc":
        if not f[k, "contact"] > 1.3 * f[k, "idle"]:
            fail.append("voices: %s shouts no higher than it mumbles" % k)


def rotors(fail):
    """Whole number of blade passes in each rotor loop: energy of the slap comb must sit on exact loop harmonics."""
    for name, slap, rev in (("rotor_light_loop", 25.0, 5.0), ("rotor_heavy_loop", 17.2, 4.3)):
        x, _ = read_wav(os.path.join(ROOT, "vehicles", name + ".wav"))
        env = signal.sosfiltfilt(hp(60), x) ** 2
        E = np.abs(np.fft.rfft(env - env.mean()))
        turns = len(x) / SR * rev
        k = int(round(len(x) / SR * slap))
        comb = E[k] / np.median(E[max(1, k - 12):k + 13])
        print("%-17s %.3f s = %.3f revolutions, %.3f blade passes, slap line %.0fx above its neighbours" % (name, len(x) / SR, turns, len(x) / SR * slap, comb))
        if abs(turns - round(turns)) > .01 or comb < 8:
            fail.append("vehicles/%s: not a whole number of revolutions" % name)


def main():
    verbose = "-v" in sys.argv
    groups = [a for a in sys.argv[1:] if not a.startswith("-")] or list(SPEC)
    fail = []
    sn = spec_names()
    jobs, pairs = [], []
    for g in groups:
        want = files(g)
        lost = sn.get(g, set()) - set(want)
        if lost:
            fail.append("%s: contract names unknown to check.py: %s" % (g, sorted(lost)))
        have = {os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(glob.escape(ROOT), g, "*")) if p.endswith((".wav", ".ogg"))}
        for extra in sorted(have - set(want)):
            fail.append("%s/%s: not in the contract" % (g, extra))
        jobs += [(g, n, b, r) for n, (b, r) in want.items()]
        by = {}
        for n, (b, _) in want.items():
            by.setdefault(b, []).append(n)
        pairs += [(g, a, b) for v in by.values() for a, b in itertools.combinations(v, 2) if a in have and b in have]
    with ProcessPoolExecutor(2) as ex:
        res, tot = {}, {}
        for key, bad, m in ex.map(one, jobs, chunksize=4):
            res[key] = m
            fail += ["%s: %s" % (key, b) for b in bad]
            if m:
                t = tot.setdefault(key.split("/")[0], [0, 0.0, 0.0, 0, 0])
                t[0] += 1
                t[1] += m["kb"]
                t[2] += m["sec"]
                t[3] += m["seam"] is not None
                t[4] += bool(bad)
                if verbose:
                    print("%-34s %6.2f s  peak %5.1f  %6.1f LUFS  centroid %5.0f Hz  d30 %5.0f ms  crest %4.1f%s" % (key, m["sec"], m["peak"], m["lufs"], m["cen"], m["d30"], m["crest"],
                          "  seam: surprise %.2f, step %.2f / slope %.2f of p99.5, spectrum %.1f dB" % (m["seam"][0], m["seam"][1], m["seam"][2], m["seam"][4]) if m["seam"] else ""))
        close = []
        for g, a, b, d, c in ex.map(pair, pairs, chunksize=8):
            close.append((d, c, g, a, b))
            if d < 1.8 or c > .90:
                fail.append("%s: %s and %s are too alike (%.1f dB, correlation %.2f)" % (g, a, b, d, c))
    print("%-11s %5s %6s %8s %8s %7s" % ("group", "files", "loops", "seconds", "MB", "bad"))
    for g, t in tot.items():
        print("%-11s %5d %6d %8.1f %8.2f %7d" % (g, t[0], t[3], t[2], t[1] / 1e3, t[4]))
    print("%-11s %5d %6d %8.1f %8.2f" % ("total", *(sum(t[i] for t in tot.values()) for i in (0, 3, 2)), sum(t[1] for t in tot.values()) / 1e3))
    ranks = [m["seam"][0] for k, m in res.items() if m and m["seam"] and not k.startswith("music")]
    if ranks:
        print("\nseams: mean surprise rank %.2f over %d loops (0.5 = indistinguishable from any other moment)" % (np.mean(ranks), len(ranks)))
        if len(ranks) > 10 and np.mean(ranks) > .70:
            fail.append("loops: seams are systematically audible")
    if close:
        close.sort()
        print("\nvariants: %d pairs compared, least different: %s" % (len(close), ", ".join("%s %s|%s %.1f dB" % (g, a, b, d) for d, c, g, a, b in close[:4])))
    try:
        if "weapons" in groups:
            ordering(res, fail)
        if "voices" in groups:
            families(fail)
        if "vehicles" in groups:
            rotors(fail)
    except (OSError, ValueError) as ex_:
        fail.append("comparison skipped: %r" % ex_)
    print()
    for f in fail:
        print("FAIL", f)
    print("%d files checked, %d problems" % (len(res), len(fail)) if fail else "OK - %d files, no problems" % len(res))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
