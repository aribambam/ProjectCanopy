"""Stage K follow-up, exploratory, written after K1-K6 were read: last-year lateness on each block's own radar, fitted forward and backward in time. Run from the repo root."""
import sys,numpy as np,pandas as pd
from pathlib import Path
sys.path.insert(0,'notebooks');sys.path.insert(0,'src')
import k_keys as K
from k_keys import P
from concurrent.futures import ProcessPoolExecutor
from canopy.features.seasons import detect_plot_seasons
from canopy.features.canonical import cluster_canonical_events
from canopy.features.credit_features import canonical_event_summary
from sklearn.linear_model import LogisticRegression
STARTS={"2023-03-21":"2023-03-09","2023-10-11":"2023-10-11","2024-03-27":"2024-03-15","2024-10-17":"2024-09-23","2025-04-03":"2025-03-22","2025-10-15":"2025-10-03"}
ids=list(STARTS);prev={"2024-03-27":"2023-03-21","2024-10-17":"2023-10-11","2025-04-03":"2024-03-27","2025-10-15":"2024-10-17"}
def path(b):
    for d in ("data/timeseries_dense","data/timeseries"):
        p=Path(d)/f"{b}.parquet"
        if p.exists(): return p
def part(bs):
    o=[]
    for b in bs:
        p=path(b)
        if p is None: continue
        ts=pd.read_parquet(p);ts=ts[pd.to_datetime(ts["date"])<=K.LAST]
        for c in cluster_canonical_events(detect_plot_seasons(ts)[0],tolerance_days=30):
            d=canonical_event_summary(c)["transplant_date"]
            if d>=pd.Timestamp("2022-06-01"): o.append((b,d))
    return o
if __name__=="__main__":
    e=pd.read_csv(K.OUT/"e0_rows.csv",dtype={"fold":str});print(e.columns.tolist()[:12],len(e),e.sigma_db.unique()[:3],e.seed.unique()[:3] if "seed" in e else None)
    boxes=sorted(e["plot"].unique());print(len(boxes),boxes[:2],boxes[-2:])
    ch=[boxes[i:i+200] for i in range(0,len(boxes),200)]
    with ProcessPoolExecutor(7) as p: res=list(p.map(part,ch))
    d=pd.DataFrame([x for r in res for x in r],columns=["box","transplant"]);d.to_csv(K.OUT/"k7_box_planting.csv",index=False);print(len(d),d.box.nunique())
    o=[]
    for i,w in enumerate(ids):
        s=pd.Timestamp(STARTS[w]);nx=pd.Timestamp(STARTS[ids[i+1]]) if i+1<len(ids) else K.LAST
        x=d[(d.transplant>=s)&(d.transplant<nx)].groupby("box").transplant.min();o.append((x-s).dt.days.rename(w))
    L=pd.concat(o,axis=1)
    e["hl"]=[L.at[b,prev[w]] if (b in L.index and w in prev) else np.nan for b,w in zip(e["plot"],e.window_id)]
    print("have",e.groupby("window_id").hl.apply(lambda s:s.notna().mean()).round(3).to_dict())
    e["hl"]=e.groupby("window_id").hl.transform(lambda s:s.fillna(s.median()))
    bl=pd.read_csv(P.BLOCK,dtype={"fold":str});bl=bl[(bl.variant=="cnn_seq_feat")&(bl.sigma_db==0)][["plot","window_id","prob"]].drop_duplicates(["plot","window_id"])
    dp=pd.read_csv(P.BLOCK_DIP,dtype={"fold":str})[["plot","window_id","dip_depth"]].drop_duplicates(["plot","window_id"])
    e=e.merge(bl,on=["plot","window_id"]).merge(dp,on=["plot","window_id"])
    print("season AUCs");r=[]
    for w,g in e.groupby("window_id"):
        h=g[g.anomaly.notna()]
        yo=(h.anomaly<=P.CUT).astype(int).to_numpy()
        r.append(dict(window=w,rows=len(g),radar_bad=int(g.y.sum()),opt_rows=len(h),opt_bad=int(yo.sum()),hl_radar=P.wauc(g.y.to_numpy(),g.hl.to_numpy(),g.window_id.to_numpy()),cnn_radar=P.wauc(g.y.to_numpy(),g.prob.to_numpy(),g.window_id.to_numpy()),dip_radar=P.wauc(g.y.to_numpy(),g.dip_depth.to_numpy(),g.window_id.to_numpy()),hl_opt=P.wauc(yo,h.hl.to_numpy(),h.window_id.to_numpy()),cnn_opt=P.wauc(yo,h.prob.to_numpy(),h.window_id.to_numpy()),dip_opt=P.wauc(yo,h.dip_depth.to_numpy(),h.window_id.to_numpy())))
    print(pd.DataFrame(r).round(3).to_string(index=False))
    # forward in time: fit on 2024, score 2025; then fit on 2025, score 2024 (the second is backward, labelled).
    e["logit"]=np.log(e.prob.clip(1e-4,1-1e-4)/(1-e.prob.clip(1e-4,1-1e-4)))
    jobs=[]
    for tr,te,tag in (("2024","2025","forward"),("2025","2024","backward")):
        a,b=e[e.fold==tr],e[e.fold==te].copy()
        mu,sd=a.hl.mean(),a.hl.std()
        lr=LogisticRegression().fit(np.c_[a.logit,(a.hl-mu)/sd],a.y);print(tag,"radar coef",lr.coef_.round(3),flush=True)
        b["combo"]=lr.predict_proba(np.c_[b.logit,(b.hl-mu)/sd])[:,1]
        cols={"hl":"hl","cnn":"prob","dip":"dip_depth","combo":"combo"};pairs=[("combo","cnn"),("combo","dip"),("hl","cnn"),("hl","dip")]
        jobs.append((f"box_{tag}_radar",te,b,b.y.to_numpy(),cols,pairs))
        h=b[b.anomaly.notna()];jobs.append((f"box_{tag}_optical",te,h,(h.anomaly<=P.CUT).astype(int).to_numpy(),cols,pairs))
    with ProcessPoolExecutor(4) as p: res=list(p.map(K._job,jobs))
    A=pd.DataFrame([x for a,_ in res for x in a]);Q=pd.DataFrame([x for _,q in res for x in q])
    print(A.round(3).to_string(index=False));print(Q.round(3).to_string(index=False))
    A.to_csv('data/evaluation/k7_box_auc.csv',index=False);Q.to_csv('data/evaluation/k7_box_paired.csv',index=False)
