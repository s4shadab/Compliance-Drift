import os, sys, csv, collections
from ddl import load_history, diff
root = sys.argv[1]
rows = []
for p in sorted(os.listdir(root)):
    pd_ = os.path.join(root, p)
    h = load_history(pd_)
    mine = collections.Counter()
    for (t0, a), (t1, b) in zip(h, h[1:]):
        for cls, t, at, ex in diff(a, b):
            if cls == "TB": mine["ins"] += len(b[t])
            elif cls == "TD": mine["del"] += len(a[t])
            elif cls == "AI": mine["ins"] += 1
            elif cls == "AE": mine["del"] += 1
            elif cls == "RN_A": mine["ins"] += 1; mine["del"] += 1
            elif cls == "RN_T": mine["ins"] += len(b[t]); mine["del"] += len(a[ex])
    hec = collections.Counter()
    tp = os.path.join(pd_, "results", "transitions.csv")
    if os.path.exists(tp):
        for r in csv.DictReader(open(tp, encoding="utf-8", errors="replace"), delimiter=";"):
            e = r.get("EventType", "")
            if e.startswith("Insertion"): hec["ins"] += 1
            elif e.startswith("Deletion"): hec["del"] += 1
    rows.append((p, len(h), sum(len(v) for v in h[0][1].values()) if h else 0, mine["ins"], hec["ins"], mine["del"], hec["del"]))
n = len(rows)
exact = sum(1 for r in rows if r[3] == r[4] and r[5] == r[6])
close = sum(1 for r in rows if abs(r[3]-r[4]) <= 0.05*max(r[4],1)+1 and abs(r[5]-r[6]) <= 0.05*max(r[6],1)+1)
print("projects", n, "versions", sum(r[1] for r in rows), "exact", exact, "within5%", close)
print("total ins mine/hecate", sum(r[3] for r in rows), sum(r[4] for r in rows), "del", sum(r[5] for r in rows), sum(r[6] for r in rows))
print("empty first version:", sum(1 for r in rows if r[2]==0), " <2 versions:", sum(1 for r in rows if r[1]<2))
bad = sorted(rows, key=lambda r: -abs(r[3]-r[4])-abs(r[5]-r[6]))[:8]
for r in bad: print(r)
