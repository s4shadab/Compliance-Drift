"""Full experiment driver. Usage: python3 run_all.py <schema_root> <synthea_csv_dir> <out_dir> [n_seeds]"""
import os, sys, csv, collections, multiprocessing as mp
from ddl import load_history
from recogniser import Recogniser
from simulator import run

ROOT, SYN, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
SEEDS = int(sys.argv[4]) if len(sys.argv) > 4 else 5
QS = [0.0, 0.25, 0.5, 0.75]
NAMINGS = ["informative", "abbreviated", "opaque"]
METHODS = [("none", "context"), ("release", "context"), ("release", "combined"), ("release", "name"), ("release", "value"),
           ("cal30", "context"), ("cal90", "context"), ("cal180", "context"), ("cal365", "context"), ("structural", "context")]
CTRLS = ["C1", "C2", "C3", "C4", "C5", "C6"]
R = None


def init():
    global R
    R = Recogniser(SYN)


def work(p):
    done = os.path.join(OUT, "parts", p + ".csv")
    if os.path.exists(done):
        return p
    import simulator; simulator._DC.clear()   # diff cache is keyed by object id, valid only within one project
    h = load_history(os.path.join(ROOT, p))
    rows, cls_rows, meta = [], [], None
    for q in QS:
        for nm in NAMINGS:
            for sd in range(SEEDS):
                for m, v in METHODS:
                    ep, rep, cnt, ser, resid, conf = run(h, R, q, nm, sd, m, v)
                    agg = collections.defaultdict(lambda: [0, 0, 0.0, 0.0])
                    for c, cls, how, dd in ep:
                        a = agg[c]; a[0] += 1; a[3] += dd
                        if how == "strategy": a[1] += 1; a[2] += dd
                    for c in CTRLS:
                        a = agg[c]
                        rows.append([p, q, nm, sd, m, v, c, a[0], a[1], rep.get((c, "tp"), 0), rep.get((c, "fp"), 0), round(a[2], 3), round(a[3], 3), resid.get(c, 0)])
                    if m == "structural":
                        rows.append([p, q, nm, sd, m, v, "obj", 0, 0, rep.get(("obj", "tp"), 0), rep.get(("obj", "fp"), 0), 0, 0, 0])
                    if m == "release" and q == 0.0:
                        for cell, n in conf.items():
                            cls_rows.append([p, nm, sd, "CONF", v + ":" + cell, n])
                    if m == "none" and nm == "informative":
                        cc = collections.Counter((cls, c) for c, cls, *_ in ep)
                        for (cls, c), n in cc.items():
                            cls_rows.append([p, q, sd, cls, c, n])
                        n = len(ser)
                        pts = [ser[min(n - 1, round(i * (n - 1) / 10))] for i in range(11)]
                        cls_rows.append([p, q, sd, "CD", "series", ";".join("%.4f" % x for x in pts)])
                        if meta is None:
                            days = (h[-1][0] - h[0][0]) / 86400.0
                            meta = [p, len(h), round(days, 1), sum(len(v) for v in h[0][1].values()), len(h[0][1])] + [cnt.get(k, 0) for k in
                                    ["TB", "TD", "AI", "AE", "TC", "RN_A", "RN_T", "attrs_via_TB", "attrs_via_AI", "attrs_via_RN"]]
    os.makedirs(os.path.join(OUT, "parts"), exist_ok=True)
    for suffix, data in ((".cls", cls_rows), (".meta", [meta])):
        with open(os.path.join(OUT, "parts", p + suffix), "w", newline="") as f:
            csv.writer(f).writerows(data)
    with open(done + ".tmp", "w", newline="") as f:
        csv.writer(f).writerows(rows)
    os.replace(done + ".tmp", done)   # checkpoint: a finished project is never recomputed
    return p


if __name__ == "__main__":
    os.makedirs(os.path.join(OUT, "parts"), exist_ok=True)
    projects = sorted(d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d, "schemata")))
    with mp.Pool(2, initializer=init) as pool:
        for i, p in enumerate(pool.imap_unordered(work, projects)):
            if i % 20 == 0: print(i, p, flush=True)
    for suffix, name, head in ((".csv", "runs.csv", "project,q,naming,seed,method,variant,ctrl,n_ep,n_res,alerts_tp,alerts_fp,ttd_day_sum,expo_days,residual"),
                               (".cls", "classes.csv", "project,q,seed,cls,ctrl,n"),
                               (".meta", "projects.csv", "project,versions,days,attrs0,tables0,TB,TD,AI,AE,TC,RN_A,RN_T,attrs_via_TB,attrs_via_AI,attrs_via_RN")):
        with open(os.path.join(OUT, name), "w") as o:
            o.write(head + "\n")
            for p in projects:
                o.write(open(os.path.join(OUT, "parts", p + suffix)).read())
    print("done")
