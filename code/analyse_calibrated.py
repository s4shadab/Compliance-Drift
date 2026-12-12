"""Summary of the calibrated replay (run calibrated.py first). Usage: python analyse_calibrated.py [out_dir]"""
import sys, pandas as pd, numpy as np
from scipy import stats
out = sys.argv[1] if len(sys.argv) > 1 else "out_calibrated"
d = pd.read_csv(out + "/calibrated.csv")
def ci(x): x = np.asarray(x, float); return x.mean(), stats.t.ppf(.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))
order = ["none", "cal365", "cal180", "cal90", "cal30", "structural", "release"]
for tag, g in d.groupby("setting"):
    print("==", tag); pv = g.pivot(index="seed", columns="method", values="exposure"); rs = g.pivot(index="seed", columns="method", values="residual"); fa = g.pivot(index="seed", columns="method", values="false_alerts")
    for m in order:
        e = ci(pv[m]); print(f"  {m:11s} exposure {e[0]:12,.0f} +/- {e[1]:9,.0f} ({100 * pv[m].mean() / pv['none'].mean():6.2f}% of none)  unresolved {rs[m].mean():8.1f}  false alerts {fa[m].mean():7.1f}")
    for b in ("structural", "cal30"):
        red = 100 * (1 - pv["release"] / pv[b]); c = ci(red); print(f"  reduction release vs {b}: {c[0]:.2f}% +/- {c[1]:.2f} (min {red.min():.2f}); lower in {(pv['release'] < pv[b]).sum()}/20 seeds")
