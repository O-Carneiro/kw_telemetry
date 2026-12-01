#!/usr/bin/env python3
"""MOCK usage generator for one install. Prints SQL that is fed to the install's own kw.db through kw's
real insert views/triggers (build_modules_report, statistics_report, pomodoro_report). As real kw does,
build, deploy and modules_deploy go through build_modules_report; list and uninstall through
statistics_report. All values are random (seeded) and say nothing about real kw users. The record shapes
(build_modules, executed, timebox) are a demonstration of the pipeline, not a choice of which data kw collects.
Module names come from a pool of 60 (NAMES). A fixed set of 5 of them, drawn from the seed alone and the same in
every install, is "failure-prone": a build or deploy whose names include one fails more often. This
module<->failure link is injected on purpose, so the demo's per-module failure query has a known answer; it
says nothing about real kw.
usage: mockdata.py <idx> <N> [seed]   -> SQL on stdout; profile summary on stderr
"""
import datetime, random, sys

idx, n = int(sys.argv[1]), int(sys.argv[2])
seed = int(sys.argv[3]) if len(sys.argv) > 3 else 42
rng = random.Random(seed * 1000 + idx)
today = datetime.date.today()
POOL = range(1, 61)
# Real Linux module names with a silly twist, mock only; index k of POOL is NAMES[k - 1].
NAMES = [
    "e1000eel", "butterfs", "nougateau", "iwlwaffle", "snd_hda_otter", "ext4ox", "xfox", "kvm_pickle", "amdgnu", "i915_tuna",
    "usb_porridge", "bluetoothfish", "btusbadger", "cfg80211_cod", "macncheese80211", "r8169_radish", "igbagel", "ixgbeetle", "nvmelon", "ahcicada",
    "uvcvideowl", "hid_gerbil", "xhci_hcdonut", "nf_tapas", "vfatcat", "fusilli", "overloaf", "loopard", "dm_crepe", "wireguava",
    "tuntuna", "bridgehog", "veth_vole", "zramen", "squashfrog", "cifish", "nfsnail", "ath9kitten", "rtw88_rabbit", "mt7921emu",
    "snd_usb_avocado", "joydove", "psmoose", "thinkpad_apricot", "cdc_eaglet", "ftdi_sushi", "cp210yak", "ch341_cheetah", "v4lasagna", "videobuf2_buffalo",
    "drm_kms_kebab", "ttm_tamale", "i2c_i801_iguana", "lm75_llama", "coretempura", "k10tempeh", "sr_mousse", "sg_squid", "mei_meatball", "binfmt_muffin",
]
# A separate Random so the set is the same in every install and the per-install rng is not consumed.
PRONE = set(random.Random(seed).sample(POOL, 5))
P_FAIL_BUILD_PRONE, P_FAIL_BUILD = 0.60, 0.03
P_FAIL_DEPLOY_PRONE, P_FAIL_DEPLOY = 0.40, 0.02
P_FAIL_STATS = 0.08

grp = idx % 3                       # 0 heavy builder, 1 light config, 2 mixed
if idx in (1, 2):
    modules = lambda: 0              # installs without a .config
elif idx in (0, 3, 6):
    modules = lambda: rng.randint(520, 700)          # installs with many modules
elif grp == 0:
    modules = lambda: rng.randint(200, 480)
elif grp == 1:
    modules = lambda: rng.choice([rng.randint(10, 49), rng.randint(60, 190)])
else:
    modules = lambda: rng.randint(100, 330)

weeks_active = rng.randint(2, 8)    # installs differ in how long they have been around
join_day = rng.randint(0, 7 * (8 - weeks_active) + 6) if idx % 5 == 0 else 0   # some join late
other = []                          # (label, mean_secs, runs)
if grp in (0, 2):
    other.append(("deploy", 45, rng.randint(2, 10)))
if grp == 1:
    other.append(("list", 2, rng.randint(2, 8)))
if idx in (2, 5):
    other.append(("uninstall", 12, rng.randint(1, 3)))           
if idx % 7 == 3:
    other.append(("modules_deploy", 30, rng.randint(1, 4)))
pomo_tag = "rare-tag" if idx in (4, 5, 7) else ("kernel" if idx % 2 == 0 else None)  

def day():
    back = rng.randint(1, 7 * weeks_active)
    back = max(1, back - join_day) if join_day else back
    return (today - datetime.timedelta(days=back)).isoformat()

def hms():
    return "%02d:%02d:%02d" % (rng.randint(8, 22), rng.randint(0, 59), rng.randint(0, 59))

def draw_modules(cnt):
    return sorted(rng.sample(POOL, min(cnt, 5))) if cnt else []

def names(mods):
    return ",".join(sorted(NAMES[m - 1] for m in mods))

def status(mods, p_prone, p_other):
    return "failure" if rng.random() < (p_prone if PRONE.intersection(mods) else p_other) else "success"

def build_modules_row(label, st, secs, cnt, mod_names):
    return ("INSERT INTO build_modules_report (label_name,status,date,time,elapsed_time_in_secs,module_count,module_names) "
            f"VALUES ('{label}','{st}','{day()}','{hms()}',{secs},{cnt},'{mod_names}');")

out = []
nb = rng.randint(4, 22)
for _ in range(nb):
    cnt = modules()
    secs = max(1, int(rng.lognormvariate(0, 0.35) * (60 + cnt * 1.1)))
    # As real kw: a failed build still records its .config modules and the full runtime.
    mods = draw_modules(cnt)
    out.append(build_modules_row("build", status(mods, P_FAIL_BUILD_PRONE, P_FAIL_BUILD), secs, cnt, names(mods)))
for label, mean, runs in other:
    for _ in range(runs):
        if label in ("deploy", "modules_deploy"):
            secs = max(0, int(rng.expovariate(1 / mean)))
            cnt = modules()
            mods = draw_modules(cnt)
            st = status(mods, P_FAIL_DEPLOY_PRONE, P_FAIL_DEPLOY)
            out.append(build_modules_row(label, st, secs, cnt, names(mods)))
        else:
            st = "failure" if rng.random() < P_FAIL_STATS else "success"
            out.append(f"INSERT INTO statistics_report (label_name,status,date,time,elapsed_time_in_secs) VALUES ('{label}','{st}','{day()}','{hms()}',{max(0, int(rng.expovariate(1 / mean)))});")
if pomo_tag:
    for _ in range(rng.randint(2, 9)):
        out.append(f"INSERT INTO pomodoro_report (tag_name,date,time,duration,description) VALUES ('{pomo_tag}','{day()}','{hms()}',{rng.choice([900, 1500, 1800])},'mock');")
print("\n".join(out))
print(f"idx={idx} group={grp} builds={nb} other={[o[0] for o in other]} pomo={pomo_tag} weeks={weeks_active} join_day={join_day} failure_prone={[NAMES[m - 1] for m in sorted(PRONE)]}", file=sys.stderr)
