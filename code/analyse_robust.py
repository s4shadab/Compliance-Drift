import sys, pandas as pd, numpy as np
from scipy import stats
out = sys.argv[1] if len(sys.argv) > 1 else "out_robust"
d = pd.read_csv(out + "/robust.csv")
def ci(x):
    x = np.asarray(x, float); n = len(x); m = x.mean(); h = stats.t.ppf(0.975, n-1) * x.std(ddof=1) / np.sqrt(n) if n > 1 else 0
    return m, h
print("== MAIN, q=0.5, informative, 20 seeds: mean ± 95% CI half-width")
m = d[(d.tag == "main") & (d.naming == "informative")]
for k, g in m.groupby("key"):
    e, r, f = ci(g.exposure), ci(g.residual), ci(g.alerts_fp)
    print(f"{k:20s} exposure {e[0]:12,.0f} ± {e[1]:9,.0f}  unresolved {r[0]:8.1f} ± {r[1]:6.1f}  false {f[0]:7.1f} ± {f[1]:5.1f}  episodes {g.episodes.mean():8.1f}")
p = m.pivot(index="seed", columns="key", values="exposure")
for a, b in [("release:context", "structural:context"), ("release:context", "cal30:context"), ("release:context", "release:combined"), ("structural:context", "cal30:context")]:
    red = 100 * (1 - p[a] / p[b]); c = ci(red)
    print(f"reduction {a} vs {b}: {c[0]:.2f}% ± {c[1]:.2f}  min {red.min():.2f} max {red.max():.2f}; first 5 seeds mean {red[:5].mean():.2f}")
print("first-5-seed means:", {k: round(p[k][:5].mean()) for k in p.columns})
print("\n== q0 none"); g = d[d.tag == "q0"]; print(ci(g.episodes), ci(g.exposure), ci(g.cd_final_sum))
print("\n== Recogniser at creation, 20 seeds")
for nm in ("informative", "abbreviated", "opaque"):
    for k, g in d[(d.tag == "main") & (d.naming == nm) & d.key.str.startswith("release")].groupby("key"):
        P = g.tp / (g.tp + g.fp); R = g.tp / (g.tp + g.fn); F = 2 * P * R / (P + R)
        print(f"{nm:12s} {k:18s} P {ci(P)[0]:.3f}±{ci(P)[1]:.3f} R {ci(R)[0]:.3f}±{ci(R)[1]:.3f} F1 {ci(F)[0]:.3f}±{ci(F)[1]:.3f}  exposure {ci(g.exposure)[0]:10,.0f} ± {ci(g.exposure)[1]:7,.0f}")
print("\n== SENSITIVITY (10 seeds)")
for tag in ("mislabel", "person_share", "empty_rate", "max_lag", "table_mislabel"):
    for v, g in d[d.tag == tag].groupby("value"):
        p = g.pivot(index="seed", columns="key", values="exposure"); r = g.pivot(index="seed", columns="key", values="residual"); f = g.pivot(index="seed", columns="key", values="alerts_fp")
        red = 100 * (1 - p["release:context"] / p["structural:context"]); c = ci(red)
        P = g[g.key == "release:context"]; pr = (P.tp / (P.tp + P.fp)).mean(); rc = (P.tp / (P.tp + P.fn)).mean()
        print(f"{tag:14s} {v:5} none {p['none:context'].mean():11,.0f} | review {p['structural:context'].mean():9,.0f} (unres {r['structural:context'].mean():6.1f}, false {f['structural:context'].mean():6.0f}) | context {p['release:context'].mean():8,.0f} ± {ci(p['release:context'])[1]:6,.0f} (unres {r['release:context'].mean():5.1f}, false {f['release:context'].mean():5.0f}) | reduction {c[0]:.1f}% ± {c[1]:.1f} [min {red.min():.1f}] | P {pr:.3f} R {rc:.3f}")
print("\n== Recogniser at the creating release, q=0 (recogniser table setting), 20 seeds")
r = pd.read_csv(out + "/recog_q0.csv")
for (nm, v), g in r.groupby(["naming", "variant"]):
    if g.tp.sum() + g.fp.sum() == 0: print(f"{nm:12s}{v:9s} no positive predictions"); continue
    P = g.tp / (g.tp + g.fp); R = g.tp / (g.tp + g.fn); F = 2 * P * R / (P + R)
    print(f"{nm:12s}{v:9s} P {ci(P)[0]:.3f}±{ci(P)[1]:.3f} R {ci(R)[0]:.3f}±{ci(R)[1]:.3f} F1 {ci(F)[0]:.3f}±{ci(F)[1]:.3f}")
