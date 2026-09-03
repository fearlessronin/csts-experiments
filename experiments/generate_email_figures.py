"""Generate reproducible paper figures solely from committed result tables."""
from pathlib import Path
import shutil
import matplotlib.pyplot as plt
import polars as pl

ROOT=Path(__file__).resolve().parents[1]; FIG=ROOT/"results/figures"; DATA=ROOT/"results/figure_data"
def save(name): plt.tight_layout(); plt.savefig(FIG/name,bbox_inches="tight"); plt.close()
def architecture(name,title,middle,right):
    fig,ax=plt.subplots(figsize=(9,2.8)); ax.axis("off"); xs=[.08,.38,.72]
    for x,text in zip(xs,["Heterogeneous\nemail sources",middle,right]): ax.text(x,.5,text,ha="center",va="center",fontsize=12,bbox=dict(boxstyle="round,pad=.55",fc="#e8f0fe",ec="#2855a6"))
    for a,b in zip(xs,xs[1:]): ax.annotate("",(b-.1,.5),(a+.1,.5),arrowprops=dict(arrowstyle="->",lw=2))
    ax.set_title(title,fontsize=14); save(name)
def main():
    FIG.mkdir(parents=True,exist_ok=True); DATA.mkdir(parents=True,exist_ok=True)
    architecture("figure_a_source_csts_views.svg","One canonical substrate, multiple analytical views","CSTS canonical\nsubstrate","Tabular · graph\nsequence · trace")
    architecture("figure_e_learning_objects.svg","CSTS learning-object reuse","Canonical entities,\nrelations, observations","Entity · interaction\nsubgraph · motif states")
    source=ROOT/"results/tables/table_email_schema_robustness.csv"; shutil.copy2(source,DATA/source.name); df=pl.read_csv(source).filter(pl.col("status")=="success")
    fig,ax=plt.subplots(figsize=(7,4)); levels=sorted(df["level"].unique()); width=.35
    for i,method in enumerate(("source_baseline","csts")):
        part=df.filter(pl.col("method")==method); lookup=dict(zip(part["level"],part["semantic_coverage"])); ax.bar([j+(i-.5)*width for j in range(len(levels))],[lookup.get(x,0) for x in levels],width,label=method)
    ax.set_xticks(range(len(levels)),levels); ax.set_ylim(0,1.08); ax.set_ylabel("Semantic coverage"); ax.legend(); ax.set_title("Email schema robustness"); save("figure_b_schema_robustness.svg")
    baseline=ROOT/"results/tables/table_email_snapshot_baseline.csv"; shutil.copy2(baseline,DATA/baseline.name); b=pl.read_csv(baseline).filter(pl.col("model")=="random_forest")
    fig,ax=plt.subplots(figsize=(6,4)); ax.bar(b["representation"],b["auroc"],color=["#888888","#2855a6"]); ax.set_ylim(0,1); ax.set_ylabel("AUROC"); ax.set_title("MeAJOR snapshot classification"); save("figure_c_snapshot_comparison.svg")
    print(f"generated {len(list(FIG.glob('*.svg')))} figures")
if __name__=="__main__": main()
