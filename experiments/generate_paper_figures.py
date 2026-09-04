"""Generate deterministic, Overleaf-ready CSTS v3 figures from committed results."""
from __future__ import annotations

import argparse,csv,hashlib,io,json,math,tempfile
from pathlib import Path
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch,Rectangle
import numpy as np

ROOT=Path(__file__).resolve().parents[1]; INPUT=ROOT/"results/tables"; OUT=ROOT/"results/paper_refresh/figures"; DATA=ROOT/"results/paper_refresh/figure_data"
BLUE="#4477AA"; ORANGE="#EE6677"; GREEN="#228833"; GRAY="#777777"; LIGHT="#EEEEEE"; DARK="#222222"
mpl.rcParams.update({"font.family":"DejaVu Sans","font.size":8,"axes.labelsize":8,"xtick.labelsize":7,"ytick.labelsize":7,"legend.fontsize":7,"svg.hashsalt":"csts-v3","pdf.fonttype":42,"ps.fonttype":42})

def rows(name,required):
    with (INPUT/name).open(encoding="utf-8-sig",newline="") as f: result=list(csv.DictReader(f))
    missing=set(required)-(set(result[0]) if result else set())
    if missing: raise ValueError(f"{name}: missing columns {sorted(missing)}")
    return result
def one(data,**where):
    found=[r for r in data if all(r.get(k)==v for k,v in where.items())]
    if len(found)!=1: raise ValueError(f"expected one row for {where}, found {len(found)}")
    return found[0]
def near(actual,expected,name,tol=1e-9):
    if not math.isclose(float(actual),expected,rel_tol=0,abs_tol=tol): raise ValueError(f"{name}: expected {expected}, found {actual}")
def csv_bytes(data):
    out=io.StringIO(newline=""); w=csv.DictWriter(out,fieldnames=list(data[0]),lineterminator="\n"); w.writeheader(); w.writerows(data); return out.getvalue().encode()
def box(ax,x,y,w,h,text,fc=LIGHT,ec=DARK,lw=1,fontsize=8):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0.012",facecolor=fc,edgecolor=ec,linewidth=lw)); ax.text(x+w/2,y+h/2,text,ha="center",va="center",fontsize=fontsize)
def arrow(ax,start,end,style="->",lw=1): ax.annotate("",xy=end,xytext=start,arrowprops=dict(arrowstyle=style,color=DARK,lw=lw,shrinkA=2,shrinkB=2))
def canvas(width=7.16,height=3.4):
    fig,ax=plt.subplots(figsize=(width,height)); ax.set_xlim(0,1); ax.set_ylim(0,1); ax.axis("off"); return fig,ax
def save(fig,stem,directory):
    directory.mkdir(parents=True,exist_ok=True)
    for ext in ("pdf","svg","png"):
        kwargs={"bbox_inches":"tight","pad_inches":.03,"facecolor":"white"}
        if ext=="png": kwargs["dpi"]=350
        if ext=="pdf": kwargs["metadata"]={"Creator":"CSTS deterministic figure generator","CreationDate":None,"ModDate":None}
        if ext=="svg": kwargs["metadata"]={"Creator":"CSTS deterministic figure generator","Date":None}
        path=directory/f"{stem}.{ext}"; fig.savefig(path,**kwargs)
        if ext=="svg": path.write_text("\n".join(line.rstrip() for line in path.read_text(encoding="utf-8").splitlines())+"\n",encoding="utf-8",newline="\n")
    plt.close(fig)

def architecture(directory):
    fig,ax=canvas(height=3.6)
    box(ax,.02,.37,.15,.24,"Heterogeneous\nsources",fc="white"); box(ax,.205,.37,.15,.24,"Source-specific\nadapters",fc="#DDEAF7")
    ax.add_patch(Rectangle((.39,.12),.26,.76,facecolor="#F3F6F8",edgecolor=BLUE,linewidth=2)); ax.text(.52,.84,"CSTS semantic boundary",ha="center",color=BLUE,weight="bold")
    box(ax,.415,.55,.21,.22,"Canonical substrate\nEntities · typed relations\nObservations · time/history\nProvenance · observability\nAnnotation links",fc="white",ec=BLUE,fontsize=7.2)
    box(ax,.415,.24,.21,.18,"Learning/state objects\nEntity · interaction\nSubgraph · motif",fc="white",ec=BLUE,fontsize=7.2)
    box(ax,.70,.48,.12,.12,"Tabular",fc="#FFF3D6"); box(ax,.85,.48,.12,.12,"Graph",fc="#FFF3D6"); box(ax,.70,.29,.12,.12,"Sequence",fc="#FFF3D6"); box(ax,.85,.29,.12,.12,"Temporal trace",fc="#FFF3D6")
    box(ax,.72,.05,.23,.11,"Cyber Dynamics /\nother downstream models",fc="white",ec=ORANGE,fontsize=7)
    arrow(ax,(.17,.49),(.205,.49)); arrow(ax,(.355,.49),(.415,.66)); arrow(ax,(.52,.55),(.52,.42))
    for end in ((.70,.54),(.85,.54),(.70,.35),(.85,.35)): arrow(ax,(.625,.33),end)
    arrow(ax,(.82,.29),(.82,.16)); ax.text(.20,.28,"Interpret source\nsemantics once",ha="center",fontsize=7,color=GRAY); ax.text(.78,.72,"Project analytical\nrepresentations",ha="center",fontsize=7,color=GRAY)
    save(fig,"fig_csts_architecture",directory)

def email_csts(directory):
    fig,ax=canvas(height=4.0); ax.add_patch(Rectangle((.03,.08),.72,.84,facecolor="#F7F9FB",edgecolor=BLUE,linewidth=2)); ax.text(.05,.88,"CSTS canonical substrate + governed email vocabulary",ha="left",color=BLUE,weight="bold")
    coords={"EmailMessage":(.07,.59),"Mailbox":(.30,.72),"Domain":(.54,.72),"URL":(.30,.50),"File / attachment":(.54,.50),"DKIMSelector":(.54,.35),"IPAddress":(.30,.24),"ASN":(.54,.24)}
    for name,(x,y) in coords.items(): box(ax,x,y,.15,.09,name,fc="white",ec=DARK,fontsize=6.8)
    def rel(a,b):
        x1,y1=coords[a]; x2,y2=coords[b]; arrow(ax,(x1+.15,y1+.045),(x2,y2+.045),lw=.8)
    rel("EmailMessage","Mailbox"); rel("Mailbox","Domain"); rel("EmailMessage","URL"); rel("EmailMessage","File / attachment"); rel("EmailMessage","DKIMSelector"); rel("IPAddress","ASN")
    box(ax,.07,.36,.15,.13,"Observations\nSPF · DKIM\nDMARC · ARC",fc="#FFF3D6",ec=GREEN,fontsize=7); arrow(ax,(.145,.49),(.145,.59),lw=.8)
    box(ax,.06,.095,.63,.105,"Typed relations:  SENT_BY / SENT_TO · USES_DOMAIN · CONTAINS_URL\nHAS_ATTACHMENT · SIGNED_BY · ANNOUNCED_BY",fc="white",ec=GRAY,fontsize=6.2)
    box(ax,.79,.63,.18,.18,"Cross-cutting metadata\nProvenance\nObservability",fc="#E7F2E8",ec=GREEN,fontsize=7); arrow(ax,(.79,.72),(.75,.72),style="<->")
    box(ax,.79,.25,.18,.20,"External annotations\nphishing · benign\nsynthetic origin",fc="white",ec=ORANGE,fontsize=7); ax.text(.88,.18,"Outside canonical state",ha="center",fontsize=6.5,color=ORANGE); arrow(ax,(.79,.35),(.75,.35),style="<->")
    save(fig,"fig_email_csts",directory)

def substrate_reuse(directory,reuse,learning):
    for name,expected in (("epvme",850507),("major",62670)):
        r=one(reuse,dataset=name,status="success"); near(r["canonical_objects"],expected,f"{name} objects",0)
        for key in ("raw_reads_after_canonicalization","repeated_identity_resolution","source_specific_downstream_transforms"): near(r[key],0,f"{name} {key}",0)
    valid=[r for r in learning if r["status"]=="validated_by_tests"]
    if len(valid)!=4: raise ValueError(f"learning object count expected 4, found {len(valid)}")
    fig,ax=canvas(height=3.4); box(ax,.02,.64,.17,.15,"EPVME source\n850,507 objects",fc="white"); box(ax,.02,.24,.17,.15,"MeAJOR source\n62,670 objects",fc="white")
    box(ax,.30,.37,.25,.29,"One CSTS materialization\nper source\n\nRaw rereads: 0\nRepeated identity: 0\nSource transforms: 0",fc="#E8F0F7",ec=BLUE,fontsize=7.5); arrow(ax,(.19,.71),(.30,.56)); arrow(ax,(.19,.31),(.30,.47))
    box(ax,.65,.72,.14,.11,"Tabular",fc="#FFF3D6"); box(ax,.83,.72,.14,.11,"Graph",fc="#FFF3D6"); box(ax,.65,.53,.14,.11,"Sequence",fc="#FFF3D6"); box(ax,.83,.53,.14,.11,"Temporal trace",fc="#FFF3D6")
    box(ax,.65,.16,.32,.22,"EntityState · InteractionState\nSubgraphState · MotifState",fc="#E7F2E8",ec=GREEN,fontsize=7.5)
    for end in ((.65,.775),(.83,.775),(.65,.585),(.83,.585),(.65,.27)): arrow(ax,(.55,.52),end)
    save(fig,"fig_substrate_reuse",directory)

def schema_plot(directory,data_dir,source):
    plotted=[]
    for level in ("P0","P1","P2","P3"):
        s=one(source,dataset="epvme",level=level,method="source_baseline",status="success"); c=one(source,dataset="epvme",level=level,method="csts",status="success")
        plotted.append({"perturbation":level,"source_event_semantic_coverage":s["semantic_coverage"],"csts_semantic_coverage":c["semantic_coverage"]})
    near(plotted[1]["source_event_semantic_coverage"],2/3,"P1 source"); near(plotted[1]["csts_semantic_coverage"],1,"P1 CSTS")
    (data_dir/"fig_schema_robustness.csv").write_bytes(csv_bytes(plotted)); x=np.arange(4); width=.36
    fig,ax=plt.subplots(figsize=(3.45,2.45)); a=ax.bar(x-width/2,[float(r["source_event_semantic_coverage"]) for r in plotted],width,label="Source/event",color="white",edgecolor=DARK,hatch="///"); b=ax.bar(x+width/2,[float(r["csts_semantic_coverage"]) for r in plotted],width,label="CSTS",color=BLUE,edgecolor=DARK,hatch="...")
    ax.bar_label(a,fmt="%.3f",padding=2,fontsize=6.5); ax.bar_label(b,fmt="%.3f",padding=2,fontsize=6.5); ax.set_xticks(x,[r["perturbation"] for r in plotted]); ax.set_ylim(0,1.05); ax.set_ylabel("Semantic coverage"); ax.legend(frameon=False,ncol=2,loc="upper center",bbox_to_anchor=(.5,-.14)); ax.spines[["top","right"]].set_visible(False); save(fig,"fig_schema_robustness",directory)

def predictive_plot(directory,data_dir,source):
    plotted=[]
    for model in ("logistic_regression","random_forest"):
        for representation in ("source_event","csts"):
            r=one(source,model=model,representation=representation,status="success"); plotted.append({"model":model,"representation":representation,"auroc":r["auroc"],"ci_low":r["auroc_ci_low"],"ci_high":r["auroc_ci_high"]})
    near(one(source,model="random_forest",representation="source_event")["auroc"],.8286903017,"source RF"); near(one(source,model="random_forest",representation="csts")["auroc"],.8290657133,"CSTS RF")
    (data_dir/"fig_major_predictive_preservation.csv").write_bytes(csv_bytes(plotted)); fig,ax=plt.subplots(figsize=(3.45,2.45)); x=np.arange(2); width=.34
    for offset,rep,label,color,hatch,marker in ((-width/2,"source_event","Source/event","white","///","o"),(width/2,"csts","CSTS",BLUE,"...","s")):
        subset=[r for r in plotted if r["representation"]==rep]; y=np.array([float(r["auroc"]) for r in subset]); low=np.array([float(r["ci_low"]) for r in subset]); high=np.array([float(r["ci_high"]) for r in subset]); bars=ax.bar(x+offset,y,width,color=color,edgecolor=DARK,hatch=hatch,label=label); ax.errorbar(x+offset,y,yerr=[y-low,high-y],fmt=marker,color=DARK,capsize=3,markersize=3,linewidth=.9); ax.bar_label(bars,fmt="%.3f",padding=7,fontsize=6.5)
    ax.set_xticks(x,["Logistic regression","Random forest"]); ax.set_ylim(.65,.87); ax.set_ylabel("AUROC (95% bootstrap CI)"); ax.legend(frameon=False,ncol=2,loc="upper center",bbox_to_anchor=(.5,-.19)); ax.spines[["top","right"]].set_visible(False); save(fig,"fig_major_predictive_preservation",directory)

def auth_plot(directory,data_dir,auth):
    r=one(auth,dataset="epvme",status="success"); plotted=[]
    for mechanism in ("SPF","DKIM","DMARC","ARC"): plotted.append({"mechanism":mechanism,"before":r[f"{mechanism}_before"],"after":r[f"{mechanism}_after"]})
    for mechanism,after in (("SPF",46),("DKIM",18),("DMARC",16),("ARC",4)): near(one(plotted,mechanism=mechanism)["after"],after,f"{mechanism} after",0)
    (data_dir/"fig_authentication_recovery.csv").write_bytes(csv_bytes(plotted)); x=np.arange(4); width=.35; fig,ax=plt.subplots(figsize=(3.45,2.4)); a=ax.bar(x-width/2,[int(r["before"]) for r in plotted],width,label="Before",color="white",edgecolor=DARK,hatch="///"); b=ax.bar(x+width/2,[int(r["after"]) for r in plotted],width,label="After",color=GREEN,edgecolor=DARK,hatch="..."); ax.bar_label(a,fontsize=6.5,padding=2); ax.bar_label(b,fontsize=6.5,padding=2); ax.set_xticks(x,[r["mechanism"] for r in plotted]); ax.set_ylabel("Recovered observations"); ax.legend(frameon=False,ncol=2); ax.text(.98,.95,f"Additional recovered: {r['additional_results_recovered']}\nAmbiguous inferred: {r['ambiguous_results_inferred']}",transform=ax.transAxes,ha="right",va="top",fontsize=6.5); ax.spines[["top","right"]].set_visible(False); save(fig,"fig_authentication_recovery",directory)

def timestamp_plot(directory,data_dir,auth):
    r=one(auth,dataset="epvme",status="success"); q=json.loads(r["timestamp_quality"]); order=("PLAUSIBLE","MISSING","MALFORMED","AMBIGUOUS","IMPLAUSIBLE")
    if sum(q.values())!=49136: raise ValueError(f"timestamp total expected 49136, found {sum(q.values())}")
    plotted=[{"quality":name.title(),"count":q[name],"percent":q[name]/sum(q.values())*100} for name in order]; (data_dir/"fig_timestamp_quality.csv").write_bytes(csv_bytes(plotted)); fig,ax=plt.subplots(figsize=(3.45,2.55)); y=np.arange(5); bars=ax.barh(y,[r["percent"] for r in plotted],color=[BLUE,GRAY,ORANGE,GREEN,"white"],edgecolor=DARK,hatch=["","///","...","xx","\\\\"]); ax.set_yticks(y,[r["quality"] for r in plotted]); ax.invert_yaxis(); ax.set_xlabel("Share of messages (%)"); ax.spines[["top","right"]].set_visible(False)
    for bar,row in zip(bars,plotted): ax.text(max(bar.get_width()+.7,2.2),bar.get_y()+bar.get_height()/2,f"{row['count']:,} ({row['percent']:.2f}%)",va="center",fontsize=6.5)
    ax.set_xlim(0,76); save(fig,"fig_timestamp_quality",directory)

META={
"fig_csts_architecture":("Architecture / system model","Source semantics are interpreted once and downstream views are projected from CSTS.","Cyber Dynamics and other models are outside the CSTS semantic boundary.","CSTS standardizes or implements downstream analytical models.","CSTS v3 architecture. Source-specific semantics are mapped once into a canonical substrate, from which reusable state objects and analytical views are projected."),
"fig_email_csts":("Email-CSTS domain extension","Email adds governed vocabulary while retaining common CSTS semantics.","Authentication is observational evidence; labels remain external annotations.","Authentication mechanisms or labels are graph entities or canonical state.","Email-CSTS governed extension. Email entities and typed relations reuse the canonical substrate, authentication remains observational evidence, and labels remain external annotations."),
"fig_substrate_reuse":("Architecture / empirical reuse","One materialization per source supports four views and four state-object classes with zero repeated source work.","Object counts characterize scale, not quality.","More canonical objects imply higher dataset quality or predictive performance.","Substrate reuse across EPVME and MeAJOR. Each canonical materialization supports four analytical views and four learning-object classes without raw rereads or repeated identity resolution.")}
def metadata(data_dir):
    for stem,values in META.items():
        section,claim,important,prohibited,caption=values; (data_dir/f"{stem}.md").write_text(f"# {stem}\n\n- Intended manuscript section: {section}\n- Supported claim: {claim}\n- Important interpretation: {important}\n- Prohibited overclaim: {prohibited}\n- Suggested caption: {caption}\n",encoding="utf-8",newline="\n")
def index(data_dir):
    entries=[("fig_csts_architecture","Architecture / system model","Double-column","Repository architecture","One-time semantic interpretation and reusable projections","CSTS standardizes downstream models",META["fig_csts_architecture"][4]),("fig_email_csts","Email-CSTS domain extension","Double-column","Email domain implementation","Email extends the shared substrate","Labels/authentication are canonical entities",META["fig_email_csts"][4]),("fig_schema_robustness","Schema robustness","Single-column","table_email_schema_robustness.csv","CSTS retained coverage under tested perturbations","Universal schema robustness","EPVME semantic coverage under controlled source-representation perturbations."),("fig_substrate_reuse","Architecture / reuse","Double-column","table_email_substrate_reuse.csv; table_learning_object_validation.csv","One canonicalization supports reusable projections","Object count implies quality",META["fig_substrate_reuse"][4]),("fig_major_predictive_preservation","Predictive evaluation","Single-column","table_email_snapshot_baseline.csv","CSTS preserves predictive utility","Significant improvement or SOTA","MeAJOR AUROC with 95% bootstrap intervals for source/event and CSTS-derived representations."),("fig_authentication_recovery","Evidence quality / appendix","Single-column","table_email_authentication.csv","Conservative parsing recovers additional evidence","Natural authentication prevalence","EPVME authentication observations before and after conservative parser expansion."),("fig_timestamp_quality","Data quality / appendix","Single-column","table_email_authentication.csv","Explicit quality semantics characterize source time","Dates were corrected","EPVME timestamp-quality distribution; source timestamps remain unchanged.")]
    lines=["# Final figure index","","| Filename | Section | Placement | Source | Supported claim | Prohibited overclaim | Suggested caption |","|---|---|---|---|---|---|---|"]
    for row in entries: lines.append("| "+" | ".join(row)+" |")
    (ROOT/"results/paper_refresh/figure_index_final.md").write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")

def generate(directory,data_dir):
    directory.mkdir(parents=True,exist_ok=True); data_dir.mkdir(parents=True,exist_ok=True)
    robustness=rows("table_email_schema_robustness.csv",{"dataset","level","method","status","semantic_coverage"}); baseline=rows("table_email_snapshot_baseline.csv",{"model","representation","status","auroc","auroc_ci_low","auroc_ci_high"}); reuse=rows("table_email_substrate_reuse.csv",{"dataset","status","canonical_objects","raw_reads_after_canonicalization","repeated_identity_resolution","source_specific_downstream_transforms"}); learning=rows("table_learning_object_validation.csv",{"object_class","status"}); auth=rows("table_email_authentication.csv",{"dataset","status","SPF_after","DKIM_after","DMARC_after","ARC_after","timestamp_quality"})
    architecture(directory); email_csts(directory); substrate_reuse(directory,reuse,learning); schema_plot(directory,data_dir,robustness); predictive_plot(directory,data_dir,baseline); auth_plot(directory,data_dir,auth); timestamp_plot(directory,data_dir,auth); metadata(data_dir)

def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--verify-only",action="store_true"); args=ap.parse_args()
    if args.verify_only:
        with tempfile.TemporaryDirectory(prefix="csts-figures-") as temp:
            base=Path(temp); generate(base/"figures",base/"data"); expected={p.name:digest(p) for p in OUT.iterdir() if p.suffix in {".pdf",".svg",".png"}}; actual={p.name:digest(p) for p in (base/"figures").iterdir()};
            if expected!=actual: raise SystemExit("generated figure drift: committed outputs differ from deterministic regeneration")
            for path in OUT.glob("*.pdf"):
                if not path.read_bytes().startswith(b"%PDF"): raise SystemExit(f"invalid PDF: {path.name}")
            for path in OUT.glob("*.svg"):
                if b"<svg" not in path.read_bytes()[:1000]: raise SystemExit(f"invalid SVG: {path.name}")
            for path in OUT.glob("*.png"):
                if not path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"): raise SystemExit(f"invalid PNG: {path.name}")
            committed_data={p.name:digest(p) for p in DATA.iterdir()}; regenerated={p.name:digest(p) for p in (base/"data").iterdir()}
            if committed_data!=regenerated: raise SystemExit("figure-data or metadata drift")
        print("verified 7 figures in PDF/SVG/PNG plus quantitative data and metadata"); return 0
    generate(OUT,DATA); index(DATA); print("generated 7 figures in PDF/SVG/PNG"); return 0
if __name__=="__main__": raise SystemExit(main())
