"""Replay with governance response calibrated from the observed corpus.
Per project and seed, the response probability is drawn from the observed project-level at-creation rates; no response lag.
Usage: python3 calibrated.py <schema_root> <synthea_csv_dir> <out_dir>"""
import os, sys, csv, random, zlib, collections, multiprocessing as mp
from ddl import load_history
from recogniser import Recogniser
ROOT, SYN, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
Q_OBS = [0.0, 0.0, 0.265, 0.576, 0.926, 0.985, 0.987, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]   # 16 projects with >= 10 items created after adoption
METHODS = [("none", "context"), ("cal365", "context"), ("cal180", "context"), ("cal90", "context"), ("cal30", "context"), ("structural", "context"), ("release", "context")]
SETTINGS = [("mislabel_default", 0.10), ("mislabel_observed", 0.008)]
R = None
def init():
    global R; R = Recogniser(SYN)
def work(p):
    import simulator; simulator._DC.clear()
    h = load_history(os.path.join(ROOT, p)); rows = []
    for sd in range(20):
        q = random.Random(zlib.crc32(("%s|%d" % (p, sd)).encode())).choice(Q_OBS)
        for tag, ml in SETTINGS:
            for m, v in METHODS:
                ep, rep, cnt, ser, resid, conf = simulator.run(h, R, q, "informative", sd, m, v, mislabel=ml, max_lag=0)
                rows.append([tag, sd, m, len(ep), round(sum(e[3] for e in ep), 3), sum(resid.values()), sum(n for (c, k), n in rep.items() if k == "fp"), 1 if len(ep) else 0, q])
    return p, rows
if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    projects = sorted(d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d, "schemata")))
    agg = collections.defaultdict(lambda: [0.0] * 4); per = []
    with mp.Pool(2, initializer=init) as pool:
        for p, rows in pool.imap_unordered(work, projects):
            for r in rows:
                a = agg[tuple(r[:3])]
                for j, x in enumerate(r[3:7]): a[j] += x
                per.append([p] + r)
    with open(os.path.join(OUT, "calibrated.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["setting", "seed", "method", "episodes", "exposure", "residual", "false_alerts"])
        for k, a in sorted(agg.items()): w.writerow(list(k) + [round(x, 3) for x in a])
    with open(os.path.join(OUT, "calibrated_projects.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["project", "setting", "seed", "method", "episodes", "exposure", "residual", "false_alerts", "has", "q"]); w.writerows(per)
    print("done")
