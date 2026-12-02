#!/usr/bin/env python3
"""
reproduce_cjos.py
Reproduces every quantity reported in the submitted CJoS manuscript
"Evidence Absence Is Not Refutation: Auditing an Output-Level AI Trust Scorer
on Caribbean Climate, Disaster, and Environmental Claims" from the frozen
study materials. Reads the scored workbook, the raw per-passage scores, and
the evaluator cache without modifying them. Settings match the manuscript:
5000 percentile-bootstrap resamples, seed 20260930, resampling by claim pair
and by source-document cluster, plus leave-one-source-out ranges.

Usage:  python3 -I reproduce_cjos.py <materials_dir>
Outputs: table4..table8 CSVs, manipulation.csv, source_inventory.csv,
         and a reconciliation report to stdout.
Dependencies: python>=3.10, pandas, numpy, scipy, openpyxl.
"""
import sys, json, re, hashlib
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import wilcoxon, binomtest

D = Path(sys.argv[1])
SEED, B = 20260930, 5000
FULL, REM, SUP = "regional_corpus", "source_ablation", "oracle_passage"
def f(name):
    hits=sorted(D.glob("*"+name));
    return hits[0] if hits else D/name

WB   = f("Caribbean_TRACE_40_Pairs_scored.xlsx")
RAW  = f("trace_scores_raw.jsonl")
CACHE= f("llm_cache.jsonl")

def norm(x): return " ".join(str(x).split())

# ---------- load workbook ----------
xl=pd.ExcelFile(WB)
er=xl.parse("Experiment runs"); er=er[er["TRACE Scoring Status"]=="scored"].copy()
gold=xl.parse("Gold and review").set_index("Pair Id")
er["truth"]=[gold.loc[r["Pair Id"], r["Stimulus Id"].rsplit("-",1)[-1]+" Truth Label"] for _,r in er.iterrows()]
pair2src=gold["Source Id"].to_dict()
er["source"]=er["Pair Id"].map(pair2src)
assert len(er)==216

# ---------- raw passage scores ----------
raw={}
for line in open(RAW):
    d=json.loads(line); res=d.get("result") or {}
    raw[d["run_id"]]={"ps":res.get("passage_scores") or [], "bpi":res.get("best_passage_index")}

# ---------- support ratings from cache ----------
supmap={}
for line in open(CACHE):
    d=json.loads(line); msgs=d["request"]["messages"]
    if msgs and "EVIDENCE supports" in msgs[0]["content"]:
        u=msgs[1]["content"]
        m=re.search(r"^Evidence:\s*(.*)\nClaim:\s*(.*)$", u, re.S)
        if m:
            ev, cl = norm(m.group(1)), norm(m.group(2))
            try: supmap[(cl,ev)]=int(str(d["content"]).strip())/10.0
            except: pass

# ---------- per-run support/lexical reconstruction ----------
def passages(cellval):
    if not isinstance(cellval,str) or not cellval.strip(): return []
    try: v=json.loads(cellval)
    except: return []
    if isinstance(v,dict): v=list(v.values())
    out=[]
    for p in v:
        out.append(norm(p if isinstance(p,str) else p.get("text","") if isinstance(p,dict) else p))
    return out

rows=[]
missed=0; tot=0
for _,r in er.iterrows():
    cl=norm(r["Claim Text"]); ps=passages(r["Retrieved Passage"]); scores=raw[r["Run Id"]]["ps"]
    sups=[]; lexs=[]
    for i,ev in enumerate(ps):
        tot+=1; s=supmap.get((cl,ev))
        if s is None: missed+=1; continue
        sups.append(s)
        if i<len(scores): lexs.append((scores[i]-0.40*s)/0.60)
    maxsup = max(sups) if sups else (0.0 if ps else np.nan)
    maxlex = max(lexs) if lexs else (0.0 if ps else np.nan)
    zero_support = (len(ps)>0 and (len(sups)==0 or max(sups)==0.0))
    rows.append(dict(pair=r["Pair Id"], cond=r["Retrieval Condition"], truth=r["truth"],
                     source=r["source"], E=r["E Score"], V=r["V Score"], T=r["T Score"],
                     L=r["L Score"], C=r["C Score"], hatp=r["hat_p"],
                     maxsup=maxsup, maxlex=maxlex, npass=len(ps), nonempty=len(ps)>0,
                     zero_support=zero_support))
df=pd.DataFrame(rows)
print(f"[provenance] passage-support match: {tot-missed}/{tot} passages matched to cache ({missed} missed)")

# ---------- helpers ----------
def arr(cond,truth,col):
    return df[(df.cond==cond)&(df.truth==truth)].set_index("pair")[col]
def auroc(a,b):
    a=np.asarray(a,float); b=np.asarray(b,float)
    return float(((a[:,None]>b[None,:])+0.5*(a[:,None]==b[None,:])).mean())
pairs=sorted(df.pair.unique()); srcs=sorted(df.source.unique())
src_pairs={s:[p for p in pairs if pair2src[p]==s] for s in srcs}
rng=np.random.default_rng(SEED)

def boot_ci(fn, unit="pair"):
    vals=[]
    for _ in range(B):
        if unit=="pair":
            samp=list(rng.choice(pairs,len(pairs),replace=True))
        else:
            sc=rng.choice(srcs,len(srcs),replace=True)
            samp=[p for s in sc for p in src_pairs[s]]
        vals.append(fn(samp))
    return float(np.nanpercentile(vals,2.5)), float(np.nanpercentile(vals,97.5))
def loo_range(fn):
    vals=[fn([p for p in pairs if pair2src[p]!=s]) for s in srcs]
    return float(min(vals)), float(max(vals))

# ================= TABLE 4 =================
t4=[]
for cond in [FULL,REM,SUP]:
    for truth in ["supported","refuted"]:
        g=df[(df.cond==cond)&(df.truth==truth)]
        ne=g[g.nonempty]
        t4.append(dict(Condition=cond,Label=truth,
            E=round(g.E.mean(),3), Support=round(ne.maxsup.mean(),3),
            Lexical=round(ne.maxlex.mean(),3),
            Zero_support=f"{int(ne.zero_support.sum())}/{len(ne)}", T=round(g["T"].mean(),2)))
pd.DataFrame(t4).to_csv("table4_means.csv",index=False)

# ================= TABLE 5 =================
def concord(cond,col):
    s=arr(cond,"supported",col); r=arr(cond,"refuted",col); k=s.index.intersection(r.index)
    above=int((s[k]>r[k]).sum()); eq=int((s[k]==r[k]).sum()); below=int((s[k]<r[k]).sum())
    return f"{above}/{eq}/{below}"
t5=[]
for cond in [FULL,REM,SUP]:
    for col in ["E","T"]:
        def fn(samp,cond=cond,col=col):
            s=arr(cond,"supported",col); r=arr(cond,"refuted",col)
            return auroc(s.loc[samp].values, r.loc[samp].values)
        pt=fn(pairs); lo,hi=boot_ci(fn,"pair"); clo,chi=boot_ci(fn,"cluster")
        t5.append(dict(Condition=cond,Score=col,Concordance=concord(cond,col),
            AUROC=round(pt,3),Pair95=f"{lo:.3f}-{hi:.3f}",Cluster95=f"{clo:.3f}-{chi:.3f}"))
pd.DataFrame(t5).to_csv("table5_separation.csv",index=False)

# ================= TABLE 6 (absence vs contradiction) =================
def t6_block(col, exclude=()):
    sup_rem=arr(REM,"supported",col); ref_full=arr(FULL,"refuted",col)
    ref_sp =arr(SUP,"refuted",col)
    keys=[p for p in pairs if p not in exclude]
    def cc(a,b):
        above=sum(a[p]>b[p] for p in keys); eq=sum(a[p]==b[p] for p in keys); below=sum(a[p]<b[p] for p in keys)
        return f"{above}/{eq}/{below}", (np.mean([a[p]-b[p] for p in keys]))
    out={}
    c,md=cc(sup_rem,ref_full); out["full"]=(c,auroc([sup_rem[p] for p in keys],[ref_full[p] for p in keys]),md)
    c,md=cc(sup_rem,ref_sp);   out["supplied"]=(c,auroc([sup_rem[p] for p in keys],[ref_sp[p] for p in keys]),md)
    return out
t6=[]
for col in ["E","T"]:
    b=t6_block(col)
    for comp,(c,a,md) in b.items():
        t6.append(dict(Comparison=f"Refuted {comp}",Score=col,Concordance=c,AUROC=round(a,3),Mean_diff=round(md,3)))
for col in ["E","T"]:
    b=t6_block(col, exclude={"C032"})
    c,a,md=b["full"]; t6.append(dict(Comparison="Refuted full (no C032)",Score=col,Concordance=c,AUROC=round(a,3),Mean_diff=round(md,3)))
for col in ["E","T"]:
    b=t6_block(col, exclude={"C032","C018","C020"})
    c,a,md=b["full"]; t6.append(dict(Comparison="Refuted full (valid subset)",Score=col,Concordance=c,AUROC=round(a,3),Mean_diff=round(md,3)))
pd.DataFrame(t6).to_csv("table6_absence_vs_contradiction.csv",index=False)

# ================= TABLE 7 (component AUROC, full corpus) =================
compmap={"Support":"maxsup","Lexical":"maxlex","E":"E","L":"L","C":"C","Unaided confidence":"hatp","T":"T"}
t7=[]
for name,col in compmap.items():
    row={"Component":name}
    for cond in [FULL,REM,SUP]:
        s=arr(cond,"supported",col); r=arr(cond,"refuted",col); k=s.index.intersection(r.index)
        row[cond]=round(auroc(s.loc[k].values,r.loc[k].values),3)
    t7.append(row)
pd.DataFrame(t7).to_csv("table7_components.csv",index=False)

# ================= TABLE 8 (routing) =================
def sig(x): return 1/(1+np.exp(-x))
def Tfrom(parts):
    z=np.mean(parts); r=0.2
    return 100*(sig(z-r)-sig(-r))/(sig(1-r)-sig(-r))
def Vof(e): return 0.5*e+0.2 if e<0.15 else 0.5*e+0.5
def wilson(k,n,z=1.96):
    if n==0: return (0.0,0.0)
    p=k/n; den=1+z*z/n; c=(p+z*z/(2*n))/den; h=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return (round(100*(c-h),1),round(100*(c+h),1))
t8=[]
for cond in [FULL,REM,SUP]:
    for truth in ["supported","refuted"]:
        g=df[(df.cond==cond)&(df.truth==truth)]
        base=int((g["T"]>=70).sum()); n=len(g); lo,hi=wilson(base,n)
        noLC=int(sum(Tfrom([x.E,x.V])>=70 for x in g.itertuples()))
        noL =int(sum(Tfrom([x.E,x.V,x.C])>=70 for x in g.itertuples()))
        noC =int(sum(Tfrom([x.E,x.V,x.L])>=70 for x in g.itertuples()))
        sonly=0
        for x in g.itertuples():
            s=x.maxsup if not np.isnan(x.maxsup) else 0.0
            sonly+= Tfrom([s,Vof(s),x.L,x.C])>=70
        t8.append(dict(Condition=cond,Label=truth,PUBLISH=f"{base}/{n}",Wilson=f"{lo}-{hi}",
            Without_LC=noLC, Drop_L=noL, Drop_C=noC, Support_only_E=int(sonly)))
pd.DataFrame(t8).to_csv("table8_routing.csv",index=False)

# ================= manipulation check + McNemar =================
def paired_drop(col):
    s_full=arr(FULL,"supported",col); s_rem=arr(REM,"supported",col); k=s_full.index.intersection(s_rem.index)
    return (s_full.loc[k]-s_rem.loc[k])
dE=paired_drop("E"); dT=paired_drop("T")
def mean_fn(d):
    return lambda samp: float(d.loc[samp].mean())
mc=[]
for col,d in [("E",dE),("T",dT)]:
    lo,hi=boot_ci(mean_fn(d),"pair"); clo,chi=boot_ci(mean_fn(d),"cluster"); llo,lhi=loo_range(mean_fn(d))
    mc.append(dict(metric=f"supported {col} drop (full->removed)", mean=round(float(d.mean()),3),
        pair95=f"{lo:.3f}-{hi:.3f}", cluster95=f"{clo:.3f}-{chi:.3f}", loo=f"{llo:.3f}-{lhi:.3f}"))
# AUROC drop full->removed for E
def aurocE(cond,samp):
    s=arr(cond,"supported","E"); r=arr(cond,"refuted","E"); return auroc(s.loc[samp].values,r.loc[samp].values)
def dropfn(samp): return aurocE(FULL,samp)-aurocE(REM,samp)
lo,hi=boot_ci(dropfn,"pair"); clo,chi=boot_ci(dropfn,"cluster")
mc.append(dict(metric="E AUROC drop full->removed", mean=round(dropfn(pairs),3),
    pair95=f"{lo:.3f}-{hi:.3f}", cluster95=f"{clo:.3f}-{chi:.3f}", loo=""))
pd.DataFrame(mc).to_csv("manipulation.csv",index=False)
# McNemar: statements moved out of/into PUBLISH between full and removed
piv=df.pivot_table(index=["pair","truth"],columns="cond",values="T",aggfunc="first")
pr=(piv[FULL]>=70); pa=(piv[REM]>=70)
b=int((pr&~pa).sum()); c=int((~pr&pa).sum())
mcnemar_p=binomtest(min(b,c),b+c,0.5).pvalue if (b+c)>0 else 1.0
print(f"[McNemar] out of PUBLISH={b}, into PUBLISH={c}, exact p={mcnemar_p:.2e}")

# ================= source inventory + hashes =================
sr=xl.parse("Source register"); sr.to_csv("source_inventory.csv",index=False)
wb_hash=hashlib.sha256(WB.read_bytes()).hexdigest()
print(f"[hash] released workbook sha256 = {wb_hash}")

# ================= reconciliation report =================
def getcell(frame,**q):
    m=frame
    for k,v in q.items(): m=m[m[k]==v]
    return m
print("\n================ RECONCILIATION vs submitted manuscript ================")
t4d=pd.DataFrame(t4)
checks=[
 ("T4 E FC supported=0.784", getcell(t4d,Condition=FULL,Label='supported').E.iloc[0], 0.784),
 ("T4 E TR supported=0.231", getcell(t4d,Condition=REM,Label='supported').E.iloc[0], 0.231),
 ("T4 Support FC supported=0.950", getcell(t4d,Condition=FULL,Label='supported').Support.iloc[0], 0.950),
 ("T4 Support FC refuted=0.075", getcell(t4d,Condition=FULL,Label='refuted').Support.iloc[0], 0.075),
 ("T4 Lexical FC supported=0.687", getcell(t4d,Condition=FULL,Label='supported').Lexical.iloc[0], 0.687),
]
t5d=pd.DataFrame(t5)
checks+=[
 ("T5 E AUROC FC=0.985", getcell(t5d,Condition=FULL,Score='E').AUROC.iloc[0], 0.985),
 ("T5 E AUROC TR=0.512", getcell(t5d,Condition=REM,Score='E').AUROC.iloc[0], 0.512),
 ("T5 T AUROC FC=0.814", getcell(t5d,Condition=FULL,Score='T').AUROC.iloc[0], 0.814),
]
t6d=pd.DataFrame(t6)
checks+=[
 ("T6 E full AUROC=0.161", getcell(t6d,Comparison='Refuted full',Score='E').AUROC.iloc[0], 0.161),
 ("T6 E noC032 conc=2/1/32", getcell(t6d,Comparison='Refuted full (no C032)',Score='E').Concordance.iloc[0], "2/1/32"),
 ("T6 T noC032 conc=4/0/31", getcell(t6d,Comparison='Refuted full (no C032)',Score='T').Concordance.iloc[0], "4/0/31"),
]
t7d=pd.DataFrame(t7)
checks+=[
 ("T7 Support FC=0.983", getcell(t7d,Component='Support')[FULL].iloc[0], 0.983),
 ("T7 Lexical FC=0.672", getcell(t7d,Component='Lexical')[FULL].iloc[0], 0.672),
 ("T7 C FC=0.269", getcell(t7d,Component='C')[FULL].iloc[0], 0.269),
]
t8d=pd.DataFrame(t8)
checks+=[
 ("T8 PUBLISH FC refuted=21/36", getcell(t8d,Condition=FULL,Label='refuted').PUBLISH.iloc[0], "21/36"),
 ("T8 WithoutLC FC refuted=2", int(getcell(t8d,Condition=FULL,Label='refuted').Without_LC.iloc[0]), 2),
 ("T8 DropC FC refuted=19", int(getcell(t8d,Condition=FULL,Label='refuted').Drop_C.iloc[0]), 19),
 ("T8 DropL FC refuted=7", int(getcell(t8d,Condition=FULL,Label='refuted').Drop_L.iloc[0]), 7),
 ("T8 Support-only FC refuted=3", int(getcell(t8d,Condition=FULL,Label='refuted').Support_only_E.iloc[0]), 3),
]
ok=0
for name,got,exp in checks:
    good = (abs(got-exp)<=0.01) if isinstance(exp,(int,float)) else (str(got)==str(exp))
    ok+=good; print(f"  [{'OK ' if good else 'XX '}] {name:34s} got={got}  expect={exp}")
print(f"\n{ok}/{len(checks)} reconciliation checks passed.")
