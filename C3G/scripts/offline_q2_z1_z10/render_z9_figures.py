#!/usr/bin/env python3
"""Render six publication templates from strict validated/placeholder JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


matplotlib.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"], "font.size": 9, "axes.titlesize": 11, "axes.labelsize": 10, "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8, "figure.dpi": 300, "savefig.dpi": 300, "savefig.bbox": "tight", "axes.spines.top": False, "axes.spines.right": False})
CB = ["#0077BB", "#33BBEE", "#009988", "#EE7733", "#CC3311", "#EE3377", "#BBBBBB", "#000000"]
REQUIRED = {"schema_version", "data_status", "sample_size_parents", "nominal_k", "realized_k", "methods", "success_rate", "success_ci_low", "success_ci_high", "coverage", "risk", "net_rescue", "tasks", "c2_task_success", "qcrc_task_success", "semantic_operators", "semantic_stages", "semantic_coverage"}


def load(path):
    value = json.loads(path.read_text())
    if set(value) != REQUIRED or value["schema_version"] != "qcrc_figure_input_v1":
        raise ValueError("figure input schema is not exact")
    if value["data_status"] not in {"SYNTHETIC_PLACEHOLDER", "FORMAL_VALIDATED"}:
        raise ValueError("intermediate or unknown evidence forbidden")
    return value


def save(fig, out, stem):
    fig.savefig(out / f"{stem}.pdf")
    fig.savefig(out / f"{stem}.png")
    plt.close(fig)


def render(data, out):
    out.mkdir(parents=True, exist_ok=False)
    note = "Synthetic placeholder; replace only with independently validated formal input." if data["data_status"] == "SYNTHETIC_PLACEHOLDER" else "Independently validated formal evidence."
    captions = []

    fig, ax = plt.subplots(figsize=(6.9, 2.6)); ax.axis("off")
    labels = ["Outcome-blind\nregistration", "Executable\ncontract", "Realized\nquotient", "Risk-gated\nselection", "Frozen-policy\nhandoff"]
    xs = np.linspace(0.08, 0.92, len(labels))
    for x, label, color in zip(xs, labels, CB):
        ax.text(x, .55, label, ha="center", va="center", transform=ax.transAxes, bbox={"boxstyle": "round,pad=.45", "fc": color, "ec": "black", "alpha": .20})
    for a, b in zip(xs[:-1], xs[1:]): ax.annotate("", xy=(b-.06,.55), xytext=(a+.06,.55), xycoords=ax.transAxes, arrowprops={"arrowstyle":"->","lw":1.2})
    ax.text(.5,.12,"Scientific outcomes remain sealed until completion validation",ha="center",transform=ax.transAxes,fontsize=8)
    save(fig,out,"figure_01_method_flow"); captions.append("Figure 1. QCRC-C3G method and evidence-firewall flow. " + note)

    fig, ax = plt.subplots(figsize=(3.3,2.7)); ax.bar(["Declared K","Realized K-eff"],[data["nominal_k"],data["realized_k"]],color=[CB[0],CB[2]],edgecolor="black"); ax.set_ylabel("Candidate classes (n)"); ax.set_ylim(0,max(data["nominal_k"],data["realized_k"])+1); save(fig,out,"figure_02_nominal_realized_k"); captions.append("Figure 2. Declared and realized candidate-class counts. " + note)

    values=np.array(data["success_rate"]); low=np.array(data["success_ci_low"]); high=np.array(data["success_ci_high"])
    fig, ax = plt.subplots(figsize=(5.0,3.1)); x=np.arange(len(values)); ax.bar(x,values,color=CB[:len(values)],edgecolor="black"); ax.errorbar(x,values,yerr=[values-low,high-values],fmt="none",ecolor="black",capsize=3); ax.set_xticks(x,data["methods"],rotation=18,ha="right"); ax.set_ylabel("Parent success rate"); ax.set_ylim(0,1); save(fig,out,"figure_03_parent_success"); captions.append(f"Figure 3. Parent-level success with 95% intervals (N={data['sample_size_parents']}). " + note)

    fig, ax = plt.subplots(figsize=(5.0,3.1)); ax.plot(data["coverage"],data["risk"],marker="o",color=CB[4],label="Harm risk"); ax.plot(data["coverage"],data["net_rescue"],marker="s",color=CB[0],label="Net Rescue"); ax.set_xlabel("Intervention coverage"); ax.set_ylabel("Parent rate"); ax.set_ylim(bottom=0); ax.legend(frameon=False); save(fig,out,"figure_04_risk_coverage"); captions.append("Figure 4. Risk-coverage and Net Rescue profiles. " + note)

    fig, ax = plt.subplots(figsize=(5.0,3.1)); x=np.arange(len(data["tasks"])); w=.35; ax.bar(x-w/2,data["c2_task_success"],w,label="C2",color=CB[6],edgecolor="black"); ax.bar(x+w/2,data["qcrc_task_success"],w,label="QCRC",color=CB[0],edgecolor="black"); ax.set_xticks(x,data["tasks"]); ax.set_ylabel("Parent success rate"); ax.set_ylim(0,1); ax.legend(frameon=False); save(fig,out,"figure_05_task_generalization"); captions.append("Figure 5. Task-stratified comparison against C2. " + note)

    matrix=np.array(data["semantic_coverage"]); fig, ax=plt.subplots(figsize=(5.0,3.2)); im=ax.imshow(matrix,cmap="cividis",vmin=0,vmax=1,aspect="auto"); ax.set_xticks(np.arange(len(data["semantic_stages"])),data["semantic_stages"]); ax.set_yticks(np.arange(len(data["semantic_operators"])),data["semantic_operators"]); ax.set_xlabel("Executable-contract stage"); ax.set_ylabel("Semantic operator"); fig.colorbar(im,ax=ax,label="Witness present (0/1)"); save(fig,out,"figure_06_semantic_coverage"); captions.append("Figure 6. Producer-consumer-witness semantic coverage. " + note)
    (out / "CAPTIONS.md").write_text("\n\n".join(captions)+"\n")
    return captions


def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--input",type=Path,required=True); parser.add_argument("--output-dir",type=Path,required=True); args=parser.parse_args()
    captions=render(load(args.input),args.output_dir)
    print(json.dumps({"status":"Z9_RENDER_PASS","figures":len(captions),"formats":["pdf","png"]},indent=2))
    return 0


if __name__ == "__main__": raise SystemExit(main())
