"""Enforced versus unenforced governance fields at item creation .

Reads corpus/tables/*_metrics.csv. Prints the repository-level Wilcoxon signed-rank test and the
item-level McNemar exact test, writes repository_fields.csv, and draws enforcement_figure.png and enforcement_figure.pdf.
Run from corpus/:  python enforcement_test.py > enforcement_output.txt
"""
import glob
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

m = pd.concat([pd.read_csv(f) for f in sorted(glob.glob("tables/*_metrics.csv"))])
g = m.groupby("repo").agg(items=("metric", "size"), owner=("own0", "mean"), review=("rev0", "mean"),
                          classification=("sens0", "mean"))
g["enforced"] = g[["owner", "review"]].min(axis=1)
d = g.enforced - g.classification
print("repositories", len(g), "items", len(m))
print("enforced fields more complete than classification:", int((d > 0).sum()), "equal:", int((d == 0).sum()),
      "less:", int((d < 0).sum()))
w = stats.wilcoxon(d[d != 0], alternative="greater", method="exact")
print("one-sided Wilcoxon signed-rank: W = %.0f, exact p = %.3g" % (w.statistic, w.pvalue))
print("median difference over repositories: %.3f" % d.median())
b = int(((m.rev0 == 1) & (m.sens0 == 0)).sum()); c = int(((m.rev0 == 0) & (m.sens0 == 1)).sum())
print("items with review and no classification:", b, "| classification and no review:", c)
print("McNemar exact p = %.3g" % stats.binomtest(c, b + c, 0.5).pvalue)
g10 = g[g["items"] >= 10].sort_values(["classification", "items"])
g10.round(4).to_csv("repository_fields.csv")
print("repositories with at least ten items:", len(g10), "| owner complete:", int((g10.owner == 1).sum()),
      "| review complete:", int((g10.review == 1).sum()), "| classification 0:", int((g10.classification == 0).sum()),
      "| classification >= 0.99:", int((g10.classification >= 0.99).sum()))

plt.rcParams.update({"font.family": "serif", "font.size": 9, "pdf.fonttype": 42})
fig, ax = plt.subplots(figsize=(6.3, 4.8)); y = list(range(len(g10)))
h1 = ax.barh(y, 100 * g10.classification, color="#4C72B0", height=0.62, zorder=2)
h2 = ax.scatter(100 * g10.review, y, marker="D", s=22, color="#C44E52", zorder=3)
h3 = ax.scatter(100 * g10.owner, y, marker="|", s=70, color="black", zorder=4)
ax.set_yticks(y); ax.set_yticklabels(["%s (%d)" % (r.replace("__", "/"), n) for r, n in zip(g10.index, g10["items"])])
ax.set_xlim(0, 103); ax.set_xlabel("Items with the field at creation (%)"); ax.grid(axis="x", color="#DDDDDD", lw=0.6, zorder=0)
for s in ("top", "right"): ax.spines[s].set_visible(False)
fig.legend([h1, h2, h3], ["Classification (not enforced)", "Privacy review record (enforced)", "Owner contact (enforced)"],
           loc="upper center", ncol=3, frameon=False, fontsize=8)
fig.tight_layout(rect=(0, 0, 1, 0.95)); fig.savefig("enforcement_figure.png", dpi=600); fig.savefig("enforcement_figure.pdf")
