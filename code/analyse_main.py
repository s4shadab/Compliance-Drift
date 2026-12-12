import sys, numpy as np, pandas as pd
from scipy.stats import wilcoxon
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40); pd.set_option("display.max_rows", 400)
O = sys.argv[1]
P = pd.read_csv(O + "/projects.csv"); R = pd.read_csv(O + "/runs.csv"); C = pd.read_csv(O + "/classes.csv", names=["project","q","seed","cls","ctrl","n"], skiprows=1)
NS = R.seed.nunique()
print("== BENCHMARK"); print("projects", len(P), "releases", P.versions.sum(), "median releases", P.versions.median(), "IQR", P.versions.quantile([.25,.75]).tolist(), "median days", P.days.median(), "IQR", P.days.quantile([.25,.75]).round(0).tolist())
ch = P[["TB","TD","AI","AE","TC","RN_A","RN_T"]].sum(); print(ch.to_dict(), "total", ch.sum())
print("attrs/tables in first release", P.attrs0.sum(), P.tables0.sum(), "attrs created later via", P[["attrs_via_TB","attrs_via_AI","attrs_via_RN"]].sum().to_dict())
act = P[(P[["TB","TD","AI","AE","RN_A","RN_T"]].sum(axis=1) > 0)]
print("projects with >=1 governance-relevant change:", len(act), "| none:", len(P) - len(act))
tot = P[["TB","TD","AI","AE","RN_A","RN_T"]].sum(axis=1).sort_values(ascending=False); print("share of changes in top 10 projects: %.3f" % (tot.head(10).sum() / tot.sum()), "top RN_T project share: %.3f" % (P.RN_T.max() / P.RN_T.sum()))
print("\n== RECOGNISER as a classifier over attributes created after the first release (pooled over seeds)")
F = C[C.cls == "CONF"].copy(); F["n"] = F.n.astype(float); F["naming"] = F.q; F[["var", "cell"]] = F.ctrl.str.split(":", expand=True)
for c_ in ("tp","fp","fn","tn"): pass
g = F.groupby(["naming", "var", "cell"]).n.sum().unstack(fill_value=0).reindex(columns=["tp","fp","fn","tn"], fill_value=0)
g["precision"] = g.tp / (g.tp + g.fp); g["recall"] = g.tp / (g.tp + g.fn); g["f1"] = 2 * g.precision * g.recall / (g.precision + g.recall); g["attrs_per_seed"] = (g.tp + g.fp + g.fn + g.tn) / NS; g["prevalence"] = (g.tp + g.fn) / (g.tp + g.fp + g.fn + g.tn)
print(g[["precision", "recall", "f1", "prevalence", "attrs_per_seed"]].round(3))
print("\n== RQ1 violation episodes by change class x control, q=0, mean over seeds")
E = C[~C.cls.isin(["CD", "CONF"])].copy(); E = E[E.q.astype(float) == 0]; E["n"] = E.n.astype(float)
t = E.groupby(["cls", "ctrl"]).n.sum().div(NS).unstack(fill_value=0).round(0); t["total"] = t.sum(axis=1); print(t); print("share", (t.total / t.total.sum()).round(3).to_dict())
ev = {"TB": ch.TB, "AI": ch.AI, "RN": ch.RN_A + ch.RN_T, "AE": ch.AE, "TD": ch.TD}
print("per change event:", {k: round(float(t.total.get(k, 0) / v), 2) for k, v in ev.items()})
print("\n== drift magnitude trajectory over normalised history (mean over active projects), by q")
S = C[C.cls == "CD"].copy(); S["q"] = S.q.astype(float); S = S[S.project.isin(act.project)]
for q, g2 in S.groupby("q"):
    arr = np.array([[float(x) for x in s.split(";")] for s in g2.n]); print(q, np.round(arr.mean(0), 3), "final median %.3f" % np.median(arr[:, -1]))
R["key"] = R.method + ":" + R.variant
def summ(df):
    g = df.groupby("key")[["n_ep", "n_res", "alerts_tp", "alerts_fp", "ttd_day_sum", "expo_days", "residual"]].sum()
    o = pd.DataFrame({"episodes": g.n_ep / NS, "resolved": g.n_res / g.n_ep, "mean_days_to_resolve": g.ttd_day_sum / g.n_res, "exposure_obj_days": g.expo_days / NS,
                      "residual_at_end": g.residual / NS, "alerts": (g.alerts_tp + g.alerts_fp) / NS, "false_alerts": g.alerts_fp / NS})
    o["false_share"] = o.false_alerts / o.alerts; return o
for nm in ["informative", "abbreviated", "opaque"]:
    for q in [0.5]:
        print(f"\n== RQ2 all controls, naming={nm}, q={q}")
        d = R[(R.naming == nm) & (R.q == q)]; s = summ(d[d.ctrl != "obj"])
        so = d[d.ctrl == "obj"].groupby("key")[["alerts_tp", "alerts_fp"]].sum() / NS
        for k in so.index: s.loc[k, ["alerts", "false_alerts"]] = [so.loc[k].sum(), so.loc[k, "alerts_fp"]]; s.loc[k, "false_share"] = so.loc[k, "alerts_fp"] / so.loc[k].sum()
        print(s.round(3))
print("\n== RQ2 by q (informative): exposure per seed and resolved share")
d = R[(R.naming == "informative") & (R.ctrl != "obj")].groupby(["q", "key"])[["n_ep", "n_res", "expo_days", "residual"]].sum()
d["resolved"] = d.n_res / d.n_ep; d["expo"] = d.expo_days / NS; d["resid"] = d.residual / NS; print(d[["resolved", "expo", "resid"]].round(3).unstack(0).to_string())
print("\n== RQ2 per control, opaque naming, q=0.5: residual at end / exposure")
d = R[(R.naming == "opaque") & (R.q == 0.5) & (R.ctrl != "obj")].groupby(["key", "ctrl"])[["n_ep", "n_res", "expo_days", "residual"]].sum()
d["resolved"] = d.n_res / d.n_ep; d["expo"] = d.expo_days / NS; d["resid"] = d.residual / NS
print(d[["resolved"]].round(3).unstack(1).to_string()); print(d[["expo"]].round(0).unstack(1).to_string()); print(d[["resid"]].round(1).unstack(1).to_string())
print("\n== paired tests per project (seed-averaged exposure), q=0.5")
rng = np.random.default_rng(0)
for nm in ["informative", "opaque"]:
    d = R[(R.naming == nm) & (R.q == 0.5) & (R.ctrl != "obj")].groupby(["project", "key"]).expo_days.sum().div(NS).unstack()
    d = d[d["none:context"] > 0]; print(nm, "projects with exposure:", len(d))
    base = "release:context"
    for k in ["release:context", "release:combined", "release:name", "release:value", "cal30:context", "cal90:context", "cal180:context", "cal365:context", "structural:context"]:
        red = 1 - d[k].sum() / d["none:context"].sum()
        boot = [1 - d[k].iloc[i].sum() / d["none:context"].iloc[i].sum() for i in (rng.integers(0, len(d), len(d)) for _ in range(2000))]
        line = f"  {k}: exposure {d[k].sum():.0f} (none {d['none:context'].sum():.0f}); reduction {red:.4f} [{np.percentile(boot,2.5):.4f}, {np.percentile(boot,97.5):.4f}]"
        if k != base:
            df = d[k] - d[base]; nz = df[df != 0]
            if len(nz) > 0:
                w = wilcoxon(nz); line += f"; vs release:context n={len(nz)} W={w.statistic:.0f} p={w.pvalue:.2e} (release lower in {int((df>0).sum())}, higher in {int((df<0).sum())})"
            else: line += "; identical to release:context"
        print(line)
