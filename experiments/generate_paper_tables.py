"""Generate and verify CSTS v3 manuscript tables from committed result artifacts."""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "results" / "tables"
TABLES = ROOT / "results" / "paper_refresh" / "tables"
LATEX = ROOT / "results" / "paper_refresh" / "latex"


@dataclass(frozen=True)
class PaperTable:
    stem: str
    source: str
    exact: list[dict[str, object]]
    compact: list[dict[str, object]]
    caption: str
    label: str
    placement: str
    interpretation: str
    headers: list[str]
    align: str
    section_break: int | None = None


def read_csv(name: str, required: set[str]) -> list[dict[str, str]]:
    path = SOURCE / name
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    actual = set(rows[0]) if rows else set()
    missing = required - actual
    if missing:
        raise ValueError(f"{name}: missing required columns {sorted(missing)}")
    return rows


def one(rows: list[dict[str, str]], **match: str) -> dict[str, str]:
    found = [row for row in rows if all(row.get(key) == value for key, value in match.items())]
    if len(found) != 1:
        raise ValueError(f"expected one row for {match}, found {len(found)}")
    return found[0]


def near(actual: str | float, expected: float, name: str, tolerance: float = 1e-9) -> None:
    if not math.isclose(float(actual), expected, rel_tol=0.0, abs_tol=tolerance):
        raise ValueError(f"{name}: expected {expected}, found {actual}")


def integer(value: str) -> int:
    return int(float(value))


def latex_escape(value: object) -> str:
    text = str(value)
    replacements = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
    return "".join(replacements.get(char, char) for char in text)


def csv_text(rows: list[dict[str, object]]) -> str:
    if not rows:
        raise ValueError("cannot render an empty manuscript table")
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader(); writer.writerows(rows)
    return output.getvalue()


def latex_text(table: PaperTable) -> str:
    environment = "table*" if table.placement == "table*" else "table"
    lines = [f"\\begin{{{environment}}}[t]", r"\centering", r"\footnotesize", f"\\caption{{{table.caption}}}", f"\\label{{{table.label}}}", f"\\begin{{tabular}}{{{table.align}}}", r"\hline"]
    lines.append(" & ".join(latex_escape(header) for header in table.headers) + r" \\")
    lines.append(r"\hline")
    for index, row in enumerate(table.compact):
        if table.section_break is not None and index == table.section_break:
            lines.append(r"\hline")
        rendered=[]
        for header,value in zip(table.headers,row.values()):
            rendered.append(r"\texttt{"+latex_escape(value)+"}" if header=="Snapshot" else latex_escape(value))
        lines.append(" & ".join(rendered) + r" \\")
    lines.extend([r"\hline", r"\end{tabular}"])
    if table.stem.endswith("substrate_reuse"):
        lines.append(r"\vspace{2pt}\parbox{0.98\linewidth}{\scriptsize Views: tabular, graph, sequence, and temporal trace. Objects: EntityState, InteractionState, SubgraphState, and MotifState.}")
    if table.stem.endswith("schema_robustness"):
        lines.append(r"\vspace{2pt}\parbox{0.98\linewidth}{\scriptsize P0: original; P1: aliases/case; P2: timestamp, JSON, or MIME representation; P3: optional-field loss, authentication formatting, or repeated-header ordering.}")
    lines.append(f"\\end{{{environment}}}\n")
    return "\n".join(lines)


def markdown_text(table: PaperTable) -> str:
    return f"# {table.stem}\n\n- Source: `results/tables/{table.source}`\n- Placement: `{table.placement}`\n- Validation: exact source values checked by `python -m experiments.generate_paper_tables --verify-only`\n\n{table.interpretation}\n"


def build_tables() -> list[PaperTable]:
    profiles = read_csv("table_email_dataset_profiles.csv", {"dataset", "snapshot", "status", "message_count", "entity_count", "relation_count"})
    roles = {"epvme": "Controlled/adversarial; schema and auth robustness", "major": "Benign/phishing two-class benchmark"}
    exact1=[]; compact1=[]
    for dataset, display in (("epvme", "EPVME"), ("major", "MeAJOR")):
        row=one(profiles,dataset=dataset,status="available")
        exact1.append({"dataset":display,"snapshot":row["snapshot"],"messages":integer(row["message_count"]),"entities":integer(row["entity_count"]),"relations":integer(row["relation_count"]),"role":roles[dataset]})
        compact1.append({"Dataset":display,"Snapshot":row["snapshot"],"Messages":f"{integer(row['message_count']):,}","Entities":f"{integer(row['entity_count']):,}","Relations":f"{integer(row['relation_count']):,}","Role":roles[dataset]})

    baseline = read_csv("table_email_snapshot_baseline.csv", {"representation","model","auroc","auprc","f1_at_0_5","best_f1","auroc_ci_low","auroc_ci_high","auprc_ci_low","auprc_ci_high"})
    order=(("source_event","logistic_regression"),("csts","logistic_regression"),("source_event","random_forest"),("csts","random_forest")); exact2=[]; compact2=[]
    for representation,model in order:
        row=one(baseline,representation=representation,model=model,status="success")
        exact2.append({key:row[key] for key in ("representation","model","auroc","auprc","f1_at_0_5","best_f1","auroc_ci_low","auroc_ci_high","auprc_ci_low","auprc_ci_high")})
        compact2.append({"Representation":"Source/event" if representation=="source_event" else "CSTS","Model":"Logistic" if model=="logistic_regression" else "Random forest","AUROC":f"{float(row['auroc']):.3f}","AUPRC":f"{float(row['auprc']):.3f}","F1@0.5":f"{float(row['f1_at_0_5']):.3f}","Best F1":f"{float(row['best_f1']):.3f}","AUROC 95% CI":f"[{float(row['auroc_ci_low']):.3f}, {float(row['auroc_ci_high']):.3f}]","AUPRC 95% CI":f"[{float(row['auprc_ci_low']):.3f}, {float(row['auprc_ci_high']):.3f}]"})
    near(one(baseline,representation="source_event",model="random_forest")["auroc"],.8286903017,"source RF AUROC")
    near(one(baseline,representation="csts",model="random_forest")["auroc"],.8290657133,"CSTS RF AUROC")

    robustness = read_csv("table_email_schema_robustness.csv", {"dataset","level","method","status","semantic_coverage"}); exact3=[]; compact3=[]
    for level in ("P0","P1","P2","P3"):
        source=one(robustness,dataset="epvme",level=level,method="source_baseline",status="success"); csts=one(robustness,dataset="epvme",level=level,method="csts",status="success")
        exact3.append({"perturbation":level,"source_event_semantic_coverage":source["semantic_coverage"],"csts_semantic_coverage":csts["semantic_coverage"]})
        compact3.append({"Perturbation":level,"Source/event":f"{float(source['semantic_coverage']):.3f}","CSTS":f"{float(csts['semantic_coverage']):.3f}"})
    near(exact3[1]["source_event_semantic_coverage"],2/3,"EPVME P1 source coverage"); near(exact3[1]["csts_semantic_coverage"],1,"EPVME P1 CSTS coverage")

    reuse = read_csv("table_email_substrate_reuse.csv", {"dataset","canonical_objects","downstream_views_generated","state_object_classes_generated","raw_reads_after_canonicalization","repeated_identity_resolution","source_specific_downstream_transforms"}); exact4=[]; compact4=[]
    for dataset,display,expected in (("epvme","EPVME",850507),("major","MeAJOR",62670)):
        row=one(reuse,dataset=dataset,status="success"); views=row["downstream_views_generated"].split("|"); objects=row["state_object_classes_generated"].split("|")
        if integer(row["canonical_objects"])!=expected or len(views)!=4 or len(objects)!=4: raise ValueError(f"{dataset}: substrate reuse changed")
        if any(integer(row[key])!=0 for key in ("raw_reads_after_canonicalization","repeated_identity_resolution","source_specific_downstream_transforms")): raise ValueError(f"{dataset}: substrate reuse invariant failed")
        exact4.append({"dataset":display,"canonical_objects":row["canonical_objects"],"views_generated":len(views),"learning_object_classes":len(objects),"raw_rereads":row["raw_reads_after_canonicalization"],"repeated_identity_resolution":row["repeated_identity_resolution"],"source_specific_downstream_transforms":row["source_specific_downstream_transforms"]})
        compact4.append({"Dataset":display,"Canonical objects":f"{integer(row['canonical_objects']):,}","Views":len(views),"Objects":len(objects),"Raw rereads":integer(row["raw_reads_after_canonicalization"]),"Repeated ID":integer(row["repeated_identity_resolution"]),"Source transforms":integer(row["source_specific_downstream_transforms"])})

    learning = read_csv("table_learning_object_validation.csv", {"object_class","canonical_identity","typed_relations","temporal_support","provenance","observability","labels_excluded","view_export"}); exact5=[]; compact5=[]
    for object_class in ("EntityState","InteractionState","SubgraphState","MotifState"):
        row=one(learning,object_class=object_class)
        keys=("canonical_identity","typed_relations","temporal_support","provenance","observability","labels_excluded","view_export")
        if not all(row[key].lower()=="true" for key in keys): raise ValueError(f"{object_class}: invariant validation failed")
        exact5.append({"object_class":object_class,**{key:row[key] for key in keys}}); compact5.append({"Object":object_class,"Identity":"Yes","Typed rel.":"Yes","Time":"Yes","Provenance":"Yes","Observability":"Yes","Labels out":"Yes","View export":"Yes"})

    auth = read_csv("table_email_authentication.csv", {"dataset","SPF_before","SPF_after","DKIM_before","DKIM_after","DMARC_before","DMARC_after","ARC_before","ARC_after","additional_results_recovered","timestamp_quality","raw_evidence_preserved","ambiguous_results_inferred"}); epvme=one(auth,dataset="epvme",status="success"); quality=json.loads(epvme["timestamp_quality"])
    expected_auth={"SPF":(19,46),"DKIM":(14,18),"DMARC":(12,16),"ARC":(0,4)}
    exact6=[]; compact6=[]
    for mechanism,(before,after) in expected_auth.items():
        if (integer(epvme[f"{mechanism}_before"]),integer(epvme[f"{mechanism}_after"]))!=(before,after): raise ValueError(f"{mechanism}: authentication totals changed")
        source_before=integer(epvme[f"{mechanism}_before"]); source_after=integer(epvme[f"{mechanism}_after"])
        exact6.append({"part":"Authentication","measure":mechanism,"before":source_before,"after":source_after,"count":""}); compact6.append({"Part":"Authentication","Measure":mechanism,"Before":source_before,"After":source_after,"Count":""})
    if sum(quality.values())!=49136 or integer(epvme["additional_results_recovered"])!=39 or integer(epvme["ambiguous_results_inferred"])!=0 or epvme["raw_evidence_preserved"].lower()!="true": raise ValueError("EPVME evidence-quality invariants changed")
    recovered=integer(epvme["additional_results_recovered"]); inferred=integer(epvme["ambiguous_results_inferred"]); preserved="Yes" if epvme["raw_evidence_preserved"].lower()=="true" else "No"
    exact6.extend([{"part":"Authentication","measure":"Additional recovered","before":"","after":"","count":recovered},{"part":"Authentication","measure":"Ambiguous inferred","before":"","after":"","count":inferred},{"part":"Evidence","measure":"Raw evidence preserved","before":"","after":"","count":preserved}])
    compact6.extend([{"Part":"Authentication","Measure":"Additional recovered","Before":"","After":"","Count":recovered},{"Part":"Authentication","Measure":"Ambiguous inferred","Before":"","After":"","Count":inferred},{"Part":"Evidence","Measure":"Raw preserved","Before":"","After":"","Count":preserved}])
    auth_rows=len(compact6)
    for measure in ("PLAUSIBLE","MISSING","MALFORMED","AMBIGUOUS","IMPLAUSIBLE"):
        exact6.append({"part":"Timestamp quality","measure":measure.title(),"before":"","after":"","count":quality[measure]}); compact6.append({"Part":"Timestamp quality","Measure":measure.title(),"Before":"","After":"","Count":f"{quality[measure]:,}"})

    pipeline = read_csv("table_pipeline_reuse.csv", {"architecture","identity_resolution_implementations","graph_construction_implementations","view_transformations","raw_rereads_after_ingestion"}); exact7=[]; compact7=[]
    for architecture,display,expected in (("without_csts","Without CSTS",(2,2,4,4)),("with_csts","With CSTS",(1,1,4,0))):
        row=one(pipeline,architecture=architecture); values=tuple(integer(row[key]) for key in ("identity_resolution_implementations","graph_construction_implementations","view_transformations","raw_rereads_after_ingestion"))
        if values!=expected: raise ValueError(f"{architecture}: pipeline accounting changed")
        exact7.append({"architecture":display,"identity_resolution_implementations":values[0],"graph_construction_implementations":values[1],"view_transformations":values[2],"raw_rereads_after_ingestion":values[3]}); compact7.append({"Architecture":display,"Identity impl.":values[0],"Graph impl.":values[1],"View transforms":values[2],"Raw rereads":values[3]})

    return [
      PaperTable("table_v3_01_dataset_profiles","table_email_dataset_profiles.csv",exact1,compact1,"Real email corpora used in the CSTS v3 evaluation. Raw corpora and full CSTS materializations remain outside Git; immutable snapshot identifiers and checksums are retained for reproducibility.","tab:email-datasets","table*","EPVME supports controlled adversarial and schema/authentication analysis; MeAJOR supplies the real two-class benchmark.",list(compact1[0]),"llllll"),
      PaperTable("table_v3_02_major_preservation","table_email_snapshot_baseline.csv",exact2,compact2,"MeAJOR two-class classification using source/event and CSTS-derived representations. CSTS preserves essentially the same predictive utility while supporting canonical downstream reuse.","tab:major-preservation","table*","CSTS does not materially outperform the source/event representation. It preserves predictive utility while decoupling the model from source-specific semantics; bootstrap intervals overlap, so no significant improvement is claimed.",list(compact2[0]),"llllllll"),
      PaperTable("table_v3_03_schema_robustness","table_email_schema_robustness.csv",exact3,compact3,"Semantic coverage under controlled EPVME source-representation perturbations. CSTS retained complete canonical coverage under all tested perturbations; the literal source/event path lost coverage under the P1 alias/case perturbation.","tab:email-schema-robustness","table","Only the P1 alias/case perturbation reduces literal source/event coverage. CSTS remains at complete coverage for all tested perturbations.",list(compact3[0]),"lcc"),
      PaperTable("table_v3_04_substrate_reuse","table_email_substrate_reuse.csv",exact4,compact4,"Substrate-reuse results. A single canonical materialization supports multiple analytical views and learning-object families without rereading raw telemetry or repeating source-specific semantic reconstruction.","tab:substrate-reuse","table*","Both real materializations produce four views and four learning-object classes with no post-canonicalization raw rereads, repeated identity resolution, or source-specific downstream transforms.",list(compact4[0]),"lrrrrrr"),
      PaperTable("table_v3_05_learning_object_validation","table_learning_object_validation.csv",exact5,compact5,"Validation of the four CSTS learning-object classes against the representational invariants defined by the substrate.","tab:learning-object-validation","table*","All four object classes satisfy the tested identity, relation, time, provenance, observability, label-exclusion, and export invariants.",list(compact5[0]),"lccccccc"),
      PaperTable("table_v3_06_evidence_quality","table_email_authentication.csv",exact6,compact6,"Evidence-quality characterization for EPVME. Conservative parsing increased recoverable authentication observations while preserving source evidence and inferring no ambiguous authentication result; timestamp anomalies are retained as source truth and characterized separately through derived quality metadata.","tab:evidence-quality","table","Authentication recovery is conservative: 39 additional results are recovered, raw evidence is preserved, and zero ambiguous results become assertions. Timestamp quality is derived metadata and never rewrites source time.",list(compact6[0]),"llrrr",auth_rows),
      PaperTable("table_v3_07_pipeline_reuse","table_pipeline_reuse.csv",exact7,compact7,"Objective source-to-model pipeline reuse accounting.","tab:pipeline-reuse","table","Appendix-eligible. CSTS centralizes identity and graph infrastructure and removes post-ingestion raw rereads, while all four downstream representation transformations remain necessary.",list(compact7[0]),"lrrrr"),
    ]


def outputs(table: PaperTable) -> dict[Path,str]:
    return {TABLES/f"{table.stem}_exact.csv":csv_text(table.exact),TABLES/f"{table.stem}.csv":csv_text(table.compact),LATEX/f"{table.stem}.tex":latex_text(table),TABLES/f"{table.stem}.md":markdown_text(table)}


def main() -> int:
    parser=argparse.ArgumentParser(); parser.add_argument("--verify-only",action="store_true"); args=parser.parse_args(); tables=build_tables()
    generated={path:text for table in tables for path,text in outputs(table).items()}
    if args.verify_only:
        failures=[str(path.relative_to(ROOT)) for path,text in generated.items() if not path.exists() or path.read_text(encoding="utf-8")!=text]
        if failures: raise SystemExit("generated table mismatch: " + ", ".join(failures))
        print(f"verified {len(tables)} tables and {len(generated)} artifacts"); return 0
    TABLES.mkdir(parents=True,exist_ok=True); LATEX.mkdir(parents=True,exist_ok=True)
    for path,text in generated.items(): path.write_text(text,encoding="utf-8",newline="\n")
    print(f"generated {len(tables)} tables and {len(generated)} artifacts"); return 0


if __name__ == "__main__": raise SystemExit(main())
