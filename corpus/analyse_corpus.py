import pandas as pd, numpy as np, glob
m=pd.concat([pd.read_csv(f) for f in glob.glob("tables/*_metrics.csv")]); s=pd.concat([pd.read_csv(f) for f in glob.glob("tables/*_series.csv")])
s=s[s.repo.isin(m.repo.unique())]
print("repos",m.repo.nunique(),"metrics",len(m),"versions",len(s),"span",s.date.min(),s.date.max(),"metric-days",round(m.alive_days.sum()))
adopt=m.dropna(subset=["t_sens"]).groupby("repo").t_sens.min(); m["adopt"]=m.repo.map(adopt)
m["post"]=m.t_first>m.adopt   # created after the repo first used a classification
def cov(d,c0,tc,label):
    n=len(d); a=d[c0].sum(); later=((d[c0]==0)&d[tc].notna()).sum(); never=n-a-later
    lag=((d[tc]-d.t_first)/86400)[(d[c0]==0)&d[tc].notna()]
    print(f"{label:38s} n={n:5d} at creation {a:5d} ({100*a/n:5.1f}%) later {later:4d} never {never:4d} | lag median {lag.median() if len(lag) else float('nan'):.0f} d, p90 {lag.quantile(.9) if len(lag) else float('nan'):.0f} d")
cov(m,"sens0","t_sens","classification, all"); cov(m[m.post==True],"sens0","t_sens","classification, after adoption"); cov(m[m.post!=True],"sens0","t_sens","classification, before adoption")
cov(m,"rev0","t_rev","privacy review, all"); cov(m,"own0","t_own","owner, all")
print("unclassified metric-days share: all %.1f%%, post-adoption metrics %.1f%%"%(100*m.uncls_days.sum()/m.alive_days.sum(),100*m[m.post==True].uncls_days.sum()/m[m.post==True].alive_days.sum()))
print("expiry kind at creation:",m.exp_kind0.value_counts().to_dict())
d=m[(m.exp_kind0=="date")|(m.exp_kind_last=="date")|(m.ever_exp==1)]
print("date-expiring metrics",len(d),"ever past expiry while defined",int(d.ever_exp.sum()),f"({100*d.ever_exp.mean():.1f}%)","median days past expiry",round(d[d.ever_exp==1].exp_days.median(),1),"p90",round(d[d.ever_exp==1].exp_days.quantile(.9)),"total expired metric-days",round(d.exp_days.sum()),"share of their alive days %.1f%%"%(100*d.exp_days.sum()/d.alive_days.sum()))
print("expiry changed at least once",int((d.n_exp_change>0).sum()),"| removed metrics",int((m.alive==0).sum()),"of",len(m))
r=m.groupby("repo").agg(n=("metric","size"),sens0=("sens0","mean"),post_sens0=("sens0",lambda x: np.nan),ever_exp=("ever_exp","sum"),uncls=("uncls_days","sum"),alive=("alive_days","sum"))
r["post_sens0"]=m[m.post==True].groupby("repo").sens0.mean(); r["n_post"]=m[m.post==True].groupby("repo").size(); r["uncls_share"]=r.uncls/r.alive
print(r[r.n>=40].sort_values("n",ascending=False)[["n","n_post","sens0","post_sens0","uncls_share","ever_exp"]].round(3).to_string())
p=m[(m.post==True)]; print("post-adoption unclassified at creation by repo size>=40:", p[p.repo.isin(r[r.n>=40].index)].groupby("repo").apply(lambda x: f"{int((x.sens0==0).sum())}/{len(x)}").to_dict())
print("\nreclassified after first classification:",int((m.n_sens_change>0).sum()),"of",int(m.t_sens.notna().sum()),f"({100*(m.n_sens_change>0).sum()/m.t_sens.notna().sum():.1f}%)")
print("sensitivity values (last):",m.sens_last.fillna("").value_counts().head(8).to_dict())
q=m[m.post==True].groupby("repo").agg(n=("sens0","size"),q=("sens0","mean")); q=q[q.n>=10]; print("project-level at-creation rates (n_post>=10):",len(q),q.q.round(3).sort_values().tolist()); q.to_csv("project_rates.csv")
big=m.groupby("repo").size(); print("projects with >=10 items:",int((big>=10).sum()),"; >=40:",int((big>=40).sum()))
