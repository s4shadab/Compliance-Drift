"""Robustness runs: 20 seeds for the main comparison, and one-at-a-time sensitivity to the assumed rates.
Usage: python3 robust.py <schema_root> <synthea_csv_dir> <out_dir>"""
import os, sys, csv, collections, multiprocessing as mp
from ddl import load_history
from recogniser import Recogniser
ROOT, SYN, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
METHODS = [("none", "context"), ("release", "context"), ("release", "combined"), ("release", "name"), ("release", "value"),
           ("cal30", "context"), ("cal90", "context"), ("cal180", "context"), ("cal365", "context"), ("structural", "context")]
CORE = [("none", "context"), ("release", "context"), ("structural", "context")]
SENS = [("mislabel", v, {"mislabel": v}) for v in (0.05, 0.10, 0.20, 0.30)] + \
       [("person_share", v, {"p_personal": v}) for v in (0.10, 0.20, 0.40)] + \
       [("empty_rate", v, {"p_empty": v}) for v in (0.0, 0.30, 0.60)] + \
       [("max_lag", v, {"max_lag": v}) for v in (1, 2, 5)] + [("table_mislabel", 1, {"table_mislabel": True})]
R = None
def init():
    global R; R = Recogniser(SYN)
def work(p):
    import simulator; simulator._DC.clear()
    h = load_history(os.path.join(ROOT, p))
    rows = []
    def rec(tag, val, nm, sd, m, v, res):
        ep, rep, cnt, ser, resid, conf = res
        rows.append([tag, val, nm, sd, m + ":" + v, len(ep), sum(e[2] == "strategy" for e in ep), round(sum(e[3] for e in ep), 3),
                     sum(resid.values()), sum(n for (c, k), n in rep.items() if k == "tp"), sum(n for (c, k), n in rep.items() if k == "fp"),
                     conf.get("tp", 0), conf.get("fp", 0), conf.get("fn", 0), conf.get("tn", 0), round(ser[-1], 4)])
    for sd in range(20):                       # main comparison, 20 seeds
        for nm in ("informative", "abbreviated", "opaque"):
            for m, v in (METHODS if nm == "informative" else [x for x in METHODS if x[0] == "release"]):
                rec("main", 0.5, nm, sd, m, v, simulator.run(h, R, 0.5, nm, sd, m, v))
        rec("q0", 0.0, "informative", sd, "none", "context", simulator.run(h, R, 0.0, "informative", sd, "none", "context"))
    for tag, val, kw in SENS:                  # sensitivity, 10 seeds
        for sd in range(10):
            for m, v in CORE:
                rec(tag, val, "informative", sd, m, v, simulator.run(h, R, 0.5, "informative", sd, m, v, **kw))
    return rows
if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    projects = sorted(d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d, "schemata")))
    agg = collections.defaultdict(lambda: [0.0] * 11)
    with mp.Pool(2, initializer=init) as pool:
        for i, rows in enumerate(pool.imap_unordered(work, projects)):
            for r in rows:
                a = agg[tuple(r[:5])]
                for j, x in enumerate(r[5:]): a[j] += x
            if i % 20 == 0: print(i, flush=True)
    with open(os.path.join(OUT, "robust.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["tag", "value", "naming", "seed", "key", "episodes", "resolved", "exposure", "residual", "alerts_tp", "alerts_fp", "tp", "fp", "fn", "tn", "cd_final_sum"])
        for k, a in sorted(agg.items(), key=lambda kv: tuple(map(str, kv[0]))): w.writerow(list(k) + [round(x, 3) for x in a])
    print("done")
