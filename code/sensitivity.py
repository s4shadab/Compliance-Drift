"""Sensitivity: mislabelling correlated within a new table. Usage: python3 sensitivity.py <schema_root> <synthea_csv_dir>"""
import os, sys, collections
from ddl import load_history
from recogniser import Recogniser
import simulator
R = Recogniser(sys.argv[2]); root = sys.argv[1]
tot = collections.defaultdict(lambda: [0.0, 0, 0, 0])
for p in sorted(os.listdir(root)):
    simulator._DC.clear(); h = load_history(os.path.join(root, p))
    for corr in (False, True):
        for nm in ("informative", "opaque"):
            for sd in range(5):
                for m, v in (("none", "context"), ("release", "context"), ("release", "value"), ("structural", "context")):
                    ep, rep, cnt, ser, resid, conf = simulator.run(h, R, 0.5, nm, sd, m, v, table_mislabel=corr)
                    a = tot[(corr, nm, m + ":" + v)]
                    a[0] += sum(e[3] for e in ep) / 5; a[1] += sum(resid.values()) / 5
                    a[2] += sum(n for (c, k), n in rep.items() if k == "fp") / 5
print("correlated naming strategy exposure residual false_alerts")
for k, a in sorted(tot.items()): print(k[0], k[1], k[2], round(a[0]), round(a[1], 1), round(a[2], 1))
