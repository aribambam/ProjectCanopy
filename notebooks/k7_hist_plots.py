"""Stage K follow-up, exploratory, written after K1-K6 were read: last-year lateness per plot, by season, within tile and block. Run from the repo root."""
import sys,numpy as np,pandas as pd
sys.path.insert(0,'notebooks');sys.path.insert(0,'src')
import k_keys as K
from k_keys import P
from concurrent.futures import ProcessPoolExecutor
STARTS={"2023-03-21":"2023-03-09","2023-10-11":"2023-10-11","2024-03-27":"2024-03-15","2024-10-17":"2024-09-23","2025-04-03":"2025-03-22","2025-10-15":"2025-10-03"}
ids=list(STARTS);prev={"2024-03-27":"2023-03-21","2024-10-17":"2023-10-11","2025-04-03":"2024-03-27","2025-10-15":"2024-10-17"}
def late_table():
    p=pd.read_csv(K.F_PLANT,parse_dates=["transplant"]);o=[]
    for i,w in enumerate(ids):
        s=pd.Timestamp(STARTS[w]);e=pd.Timestamp(STARTS[ids[i+1]]) if i+1<len(ids) else K.LAST
        x=p[(p.transplant>=s)&(p.transplant<e)].groupby("field").transplant.min()
        o.append(((x-s).dt.days).rename(w))
    return pd.concat(o,axis=1)
def wt(y,s,win,grp):
    d=pd.DataFrame({"y":y,"s":s,"k":pd.Series(grp).astype(str).to_numpy()+"|"+win})
    from sklearn.metrics import roc_auc_score as A
    v=[(A(g.y,g.s),g.y.sum()) for _,g in d.groupby("k") if 0<g.y.sum()<len(g) and g.s.nunique()>1]
    return float(np.average([a for a,_ in v],weights=[n for _,n in v])),len(v)
if __name__=="__main__":
    L=late_table();L.to_csv('data/evaluation/k7_lateness_wide.csv')
    r=pd.read_parquet(K.OUT/"k2_rows.parquet")
    r["hist_late"]=[L.at[f,prev[w]] if f in L.index else np.nan for f,w in zip(r.field,r.window_id)]
    print("hist available",r.groupby("window_id").hist_late.apply(lambda s:s.notna().mean()).round(3).to_dict())
    r["hist"]=r.groupby("window_id").hist_late.transform(lambda s:s.fillna(s.median()))
    out=[]
    for w,g in r.groupby("window_id"):
        for key,col in (("fixed","anomaly"),("aligned","anom_aligned"),("wide","anom_wide"),("radar",None)):
            h=g if col is None else g[g[col].notna()]
            y=h.y.to_numpy() if col is None else (h[col]<=P.CUT).astype(int).to_numpy()
            if y.sum()<5: continue
            win=h.window_id.to_numpy()
            out.append(dict(window=w,key=key,rows=len(h),bad=int(y.sum()),hist=P.wauc(y,h["hist"].to_numpy(),win),hist_tile=wt(y,h["hist"].to_numpy(),win,h.tile.to_numpy())[0],hist_box=wt(y,h["hist"].to_numpy(),win,h.box.to_numpy())[0],plot=P.wauc(y,h["plot"].to_numpy(),win),dip_block=P.wauc(y,h.dip_block.to_numpy(),win)))
    print(pd.DataFrame(out).round(3).to_string(index=False))
    # by radar type
    m=r[r.flag.isin(["none","missed_season"])];a=r[r.flag.isin(["none","amplitude_shortfall"])]
    print("radar sub-kinds by year:",[(f,"missed",round(P.wauc((g.flag=="missed_season").astype(int).to_numpy(),g["hist"].to_numpy(),g.window_id.to_numpy()),3)) for f,g in m.groupby("fold")],[(f,"weak",round(P.wauc((g.flag=="amplitude_shortfall").astype(int).to_numpy(),g["hist"].to_numpy(),g.window_id.to_numpy()),3)) for f,g in a.groupby("fold")])
    # bootstrap by year
    jobs=[]
    cols={"hist":"hist","plot":"plot","block":"block","dip_block":"dip_block"};pairs=[("hist","plot"),("hist","block"),("hist","dip_block")]
    for f,g in r.groupby("fold"):
        for key,col in (("fixed","anomaly"),("aligned","anom_aligned"),("radar",None)):
            h=g if col is None else g[g[col].notna()]
            y=h.y.to_numpy() if col is None else (h[col]<=P.CUT).astype(int).to_numpy()
            jobs.append((f"hist_{key}",f,h,y,cols,pairs))
    with ProcessPoolExecutor(6) as p: res=list(p.map(K._job,jobs))
    A=pd.DataFrame([x for a,_ in res for x in a]);Q=pd.DataFrame([x for _,q in res for x in q])
    print(A.round(3).to_string(index=False));print(Q.round(3).to_string(index=False))
    A.to_csv('data/evaluation/k7_hist_auc.csv',index=False);Q.to_csv('data/evaluation/k7_hist_paired.csv',index=False)
    # block level: box mean of plot lateness, E1 rows.
    plots=K.G._plot_rows();bx=plots.set_index("field").box
    Lb=L.join(bx).groupby("box").mean()
    e=pd.read_csv(K.OUT/"e0_rows.csv",dtype={"fold":str});e=e[(e.sigma_db==0)&(e.seed==0)&(e.window_id.isin(prev))] if "seed" in e else e
    e["hist"]=[Lb.at[b,prev[w]] if b in Lb.index else np.nan for b,w in zip(e["plot"],e.window_id)]
    print("block rows",len(e),e["hist"].notna().mean())
    e=e[e["hist"].notna()]
    bl=pd.read_csv(P.BLOCK,dtype={"fold":str});bl=bl[(bl.variant=="cnn_seq_feat")&(bl.sigma_db==0)][["plot","window_id","prob"]].drop_duplicates(["plot","window_id"])
    dp=pd.read_csv(P.BLOCK_DIP,dtype={"fold":str})[["plot","window_id","dip_depth"]].drop_duplicates(["plot","window_id"])
    e=e.merge(bl,on=["plot","window_id"],how="left").merge(dp,on=["plot","window_id"],how="left")
    print(e[["prob","dip_depth"]].isna().mean().to_dict())
    e=e.dropna(subset=["prob","dip_depth"]);jobs=[]
    cols={"hist":"hist","block":"prob","dip_block":"dip_depth"};pairs=[("hist","block"),("hist","dip_block")]
    for f,g in e.groupby("fold"):
        h=g[g.anomaly.notna()]
        jobs.append(("block_optical",f,h,(h.anomaly<=P.CUT).astype(int).to_numpy(),cols,pairs))
        jobs.append(("block_radar",f,g,g.y.to_numpy(),cols,pairs))
    with ProcessPoolExecutor(4) as p: res=list(p.map(K._job,jobs))
    A=pd.DataFrame([x for a,_ in res for x in a]);Q=pd.DataFrame([x for _,q in res for x in q])
    print(A.round(3).to_string(index=False));print(Q.round(3).to_string(index=False))
    A.to_csv('data/evaluation/k7_hist_block_auc.csv',index=False);Q.to_csv('data/evaluation/k7_hist_block_paired.csv',index=False)
