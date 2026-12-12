"""Recogniser confusion at q=0 (as in the manuscript's recogniser table), 20 seeds."""
import os, sys, csv, collections, multiprocessing as mp
from ddl import load_history
from recogniser import Recogniser
ROOT, SYN, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
R = None
def init():
    global R; R = Recogniser(SYN)
def work(p):
    import simulator; simulator._DC.clear()
    h = load_history(os.path.join(ROOT, p)); rows = []
    for sd in range(20):
        for nm in ("informative", "abbreviated", "opaque"):
            for v in ("context", "combined", "name", "value"):
                conf = simulator.run(h, R, 0.0, nm, sd, "release", v)[5]
                rows.append([nm, sd, v, conf.get("tp", 0), conf.get("fp", 0), conf.get("fn", 0), conf.get("tn", 0)])
    return rows
if __name__ == "__main__":
    projects = sorted(d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d, "schemata")))
    agg = collections.defaultdict(lambda: [0] * 4)
    with mp.Pool(2, initializer=init) as pool:
        for rows in pool.imap_unordered(work, projects, chunksize=1):
            for r in rows:
                a = agg[tuple(r[:3])]
                for j, x in enumerate(r[3:]): a[j] += x
    with open(os.path.join(OUT, "recog_q0.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["naming", "seed", "variant", "tp", "fp", "fn", "tn"])
        for k, a in sorted(agg.items()): w.writerow(list(k) + a)
    print("done")
