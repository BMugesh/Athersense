"""Reproducible Phase 4 training & benchmark script across tasks, horizons, and ablations."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from models.degradation_predictor import (
    ConstantClassifierFallback,
    build_classifier_candidates,
    build_regressor_candidates,
    predict_with_candidate,
)
from models.evaluation.evaluate_predictors import (
    evaluate_classification,
    evaluate_event_prediction_timing,
    evaluate_regression,
)
from models.feature_engineering import CausalPreprocessor, build_causal_dataset
from models.model_registry import SAVED_DIR, save_model_artifact
from simulation.simulation_config import load_config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("train_predictors")


TASK_CONFIGS = [
    {"task": "degradation", "kind": "classification", "persistence_col": "degradation_label_t", "artifact_alias": "channel_degradation_model"},
    {"task": "outage", "kind": "classification", "persistence_col": "outage_label_t", "artifact_alias": "outage_prediction_model"},
    {"task": "link_quality", "kind": "regression", "persistence_col": "link_quality_proxy_t", "artifact_alias": "link_quality_regressor"},
    {"task": "los_to_nlos", "kind": "classification", "persistence_col": "degradation_label_t", "artifact_alias": "los_transition_model"},
    {"task": "future_snr_db", "kind": "regression", "persistence_col": "snr_proxy_db_t", "artifact_alias": "future_snr_regressor"},
    {"task": "future_delay_spread_ns", "kind": "regression", "persistence_col": "rms_delay_spread_ns_t", "artifact_alias": "future_delay_spread_regressor"},
]


def _run_ablation_study(
    bundle_train,
    bundle_test,
    prep: CausalPreprocessor,
    seed: int = 42,
) -> List[Dict[str, Any]]:
    """Compare feature subsets on Task A (degradation) using Random Forest on held-out test split."""
    from sklearn.ensemble import RandomForestClassifier

    fnames = bundle_train.feature_names
    groups = {
        "full_causal_features": list(range(len(fnames))),
        "channel_only_no_kinematics": [
            i for i, n in enumerate(fnames)
            if not any(k in n for k in ("drone_", "velocity_", "speed_", "accel_", "heading_", "distance_", "radial_", "projected_"))
        ],
        "kinematics_only_no_channel": [
            i for i, n in enumerate(fnames)
            if any(k in n for k in ("drone_", "velocity_", "speed_", "accel_", "heading_", "distance_", "radial_", "projected_"))
        ],
        "instantaneous_only_no_history": [
            i for i, n in enumerate(fnames)
            if not n.endswith("_w") and "delta_1" not in n and "streak" not in n
        ],
    }

    X_tr_all = prep.transform_tabular(bundle_train.X_tabular)
    X_te_all = prep.transform_tabular(bundle_test.X_tabular)
    y_tr = bundle_train.targets["degradation"]
    y_te = bundle_test.targets["degradation"]

    results = []
    for abl_name, col_idx in groups.items():
        if len(np.unique(y_tr)) < 2:
            clf = ConstantClassifierFallback(int(y_tr[0]))
        else:
            clf = RandomForestClassifier(
                n_estimators=150, max_depth=8, min_samples_leaf=3,
                class_weight="balanced", random_state=seed, n_jobs=-1,
            )
            clf.fit(X_tr_all[:, col_idx], y_tr)
        preds = clf.predict(X_te_all[:, col_idx])
        probs = clf.predict_proba(X_te_all[:, col_idx])[:, 1]
        m = evaluate_classification(y_te, preds, probs, latency_ms=0.0)
        m["ablation"] = abl_name
        m["num_features"] = len(col_idx)
        results.append(m)
    return results


def _plot_benchmark_summary(report: Dict[str, Any], out_dir: Path) -> str:
    out_dir.mkdir(parents=True, exist_ok=True)
    primary_h = str(report["primary_horizon_steps"])
    deg_res = report["horizons"][primary_h]["tasks"]["degradation"]["models"]
    names = list(deg_res.keys())
    f1s = [deg_res[n]["test_metrics"]["f1_score"] for n in names]
    aucs = [deg_res[n]["test_metrics"]["roc_auc"] or 0.0 for n in names]

    x = np.arange(len(names))
    w = 0.35
    fig, ax = plt.subplots(figsize=(10, 4.8))
    ax.bar(x - w / 2, f1s, width=w, label="F1 Score", color="#2563eb")
    ax.bar(x + w / 2, aucs, width=w, label="ROC-AUC", color="#10b981")
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=15)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Score")
    ax.set_title(f"Phase 4 Held-Out Trajectory Benchmark — Degradation Prediction (h={report['horizons'][primary_h]['horizon_ms']} ms)")
    ax.legend()
    ax.grid(True, axis="y", alpha=0.25)
    plot_path = out_dir / "prediction_comparison.png"
    fig.tight_layout()
    fig.savefig(plot_path, dpi=180)
    plt.close(fig)
    return str(plot_path)


def train_and_evaluate(
    dataset_path: Path | None = None,
    config_path: Path | None = None,
    save_dir: Path = SAVED_DIR,
) -> Dict[str, Any]:
    config = load_config(config_path)
    seed = config.ml.random_seed
    np.random.seed(seed)

    csv_path = dataset_path or (PROJECT_ROOT / "datasets" / "dynamic_drone_channel_dataset.csv")
    df = pd.read_csv(csv_path)
    if df.empty:
        raise RuntimeError(f"Dynamic dataset is empty: {csv_path}")

    # Determine actual sampling step `dt_s` and verify configured horizons
    ts_diffs = []
    for _, grp in df.groupby("trajectory_id"):
        if len(grp) > 1:
            ts_diffs.append(float(np.median(np.diff(grp["timestamp_s"].to_numpy()))))
    dt_s = float(np.median(ts_diffs)) if ts_diffs else 0.25

    valid_horizons = [h for h in config.ml.horizons_steps if h >= 1]
    primary_h = valid_horizons[0]

    # Split strictly by trajectory (`split` column)
    train_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_df = df[df["split"] == "test"].copy()

    # Fallback if a custom dataset lacks explicit val split: hold out last train trajectory as val
    if val_df.empty and train_df["trajectory_id"].nunique() > 1:
        val_tid = list(train_df["trajectory_id"].unique())[-1]
        val_df = train_df[train_df["trajectory_id"] == val_tid].copy()
        train_df = train_df[train_df["trajectory_id"] != val_tid].copy()

    if test_df.empty and train_df["trajectory_id"].nunique() > 1:
        test_tid = list(train_df["trajectory_id"].unique())[-1]
        test_df = train_df[train_df["trajectory_id"] == test_tid].copy()
        train_df = train_df[train_df["trajectory_id"] != test_tid].copy()

    logger.info(
        "Trajectory splits | train=%s | val=%s | test=%s | dt_s=%.3fs",
        list(train_df["trajectory_id"].unique()),
        list(val_df["trajectory_id"].unique()),
        list(test_df["trajectory_id"].unique()),
        dt_s,
    )

    horizons_report: Dict[str, Any] = {}
    saved_metadata_tasks: Dict[str, Any] = {}
    primary_preprocessor: CausalPreprocessor | None = None

    for h_steps in valid_horizons:
        horizon_ms = int(round(h_steps * dt_s * 1000.0))
        tx_pos = config.primary_gnb.position

        b_train = build_causal_dataset(train_df, history_steps=config.ml.history_steps, horizon_steps=h_steps, tx_pos=tx_pos)
        b_val = build_causal_dataset(val_df, history_steps=config.ml.history_steps, horizon_steps=h_steps, tx_pos=tx_pos) if not val_df.empty else b_train
        b_test = build_causal_dataset(test_df, history_steps=config.ml.history_steps, horizon_steps=h_steps, tx_pos=tx_pos)

        # Fit preprocessing ONLY on training trajectories!
        prep = CausalPreprocessor().fit(b_train.X_tabular, b_train.X_seq)
        X_tr_tab = prep.transform_tabular(b_train.X_tabular)
        X_va_tab = prep.transform_tabular(b_val.X_tabular)
        X_te_tab = prep.transform_tabular(b_test.X_tabular)

        X_tr_seq = prep.transform_sequence(b_train.X_seq)
        X_va_seq = prep.transform_sequence(b_val.X_seq)
        X_te_seq = prep.transform_sequence(b_test.X_seq)

        if h_steps == primary_h:
            primary_preprocessor = prep

        task_results: Dict[str, Any] = {}
        for tcfg in TASK_CONFIGS:
            tname = tcfg["task"]
            tkind = tcfg["kind"]
            y_tr = b_train.targets[tname]
            y_va = b_val.targets[tname]
            y_te = b_test.targets[tname]
            pcol_idx = b_train.feature_names.index(tcfg["persistence_col"])

            if tkind == "classification":
                candidates = build_classifier_candidates(
                    input_seq_dim=X_tr_seq.shape[-1],
                    source_col_idx=pcol_idx,
                    seed=seed,
                    gru_epochs=config.ml.lstm_epochs,
                    gru_hidden=config.ml.lstm_hidden_dim,
                )
            else:
                candidates = build_regressor_candidates(
                    input_seq_dim=X_tr_seq.shape[-1],
                    source_col_idx=pcol_idx,
                    seed=seed,
                    gru_epochs=config.ml.lstm_epochs,
                    gru_hidden=config.ml.lstm_hidden_dim,
                )

            model_evals: Dict[str, Any] = {}
            best_name = None
            best_score = -np.inf if tkind == "classification" else np.inf
            best_candidate = None

            for mname, cand in candidates.items():
                kind = cand["kind"]
                model = cand["model"]

                if kind == "persistence":
                    model.fit(b_train.X_tabular, y_tr)
                elif kind == "sequence":
                    model.fit(X_tr_seq, y_tr)
                else:
                    if tkind == "classification" and len(np.unique(y_tr)) < 2:
                        cand["model"] = ConstantClassifierFallback(int(y_tr[0]) if len(y_tr) else 0)
                    else:
                        model.fit(X_tr_tab, y_tr)

                va_pred, va_prob, _ = predict_with_candidate(cand, b_val.X_tabular, X_va_tab, X_va_seq)
                te_pred, te_prob, te_lat_ms = predict_with_candidate(cand, b_test.X_tabular, X_te_tab, X_te_seq)

                if tkind == "classification":
                    val_m = evaluate_classification(y_va, va_pred, va_prob, 0.0)
                    test_m = evaluate_classification(y_te, te_pred, te_prob, te_lat_ms)
                    if tname in ("degradation", "outage"):
                        test_m["event_timing"] = evaluate_event_prediction_timing(
                            test_df, b_test.meta_df, te_pred, horizon_s=h_steps * dt_s,
                            label_col="degradation_label" if tname == "degradation" else "outage_label",
                        )
                    # Model selection score: F1 + 0.1 * PR-AUC (tie-breaker on validation)
                    sel = val_m["f1_score"] + 0.1 * (val_m["pr_auc"] or 0.0)
                    if mname != "persistence" and sel > best_score:
                        best_score = sel
                        best_name = mname
                        best_candidate = cand
                else:
                    val_m = evaluate_regression(y_va, va_pred, 0.0)
                    test_m = evaluate_regression(y_te, te_pred, te_lat_ms)
                    sel = val_m["rmse"] if val_m["rmse"] is not None else np.inf
                    if mname != "persistence" and sel < best_score:
                        best_score = sel
                        best_name = mname
                        best_candidate = cand

                model_evals[mname] = {"val_metrics": val_m, "test_metrics": test_m}

            if best_candidate is None:
                best_name = "persistence"
                best_candidate = candidates["persistence"]

            task_results[tname] = {
                "task_type": tkind,
                "best_model": best_name,
                "models": model_evals,
            }

            # Save best models for the primary forecast horizon (and canonical filenames)
            if h_steps == primary_h:
                saved_fname = save_model_artifact(
                    task_name=tname,
                    model_name=best_name,
                    candidate=best_candidate,
                    preprocessor=prep,
                    save_dir=save_dir,
                )
                # Also save canonical alias e.g. channel_degradation_model.* / outage_prediction_model.*
                ext = Path(saved_fname).suffix
                alias_fname = f"{tcfg['artifact_alias']}{ext}"
                if (save_dir / saved_fname).exists():
                    (save_dir / alias_fname).write_bytes((save_dir / saved_fname).read_bytes())

                saved_metadata_tasks[tname] = {
                    "model_name": best_name,
                    "model_kind": best_candidate["kind"],
                    "task_type": tkind,
                    "artifact_file": saved_fname,
                    "canonical_alias": alias_fname,
                    "horizon_steps": h_steps,
                    "horizon_ms": horizon_ms,
                    "test_metrics": model_evals[best_name]["test_metrics"],
                }

        ablation = _run_ablation_study(b_train, b_test, prep, seed=seed) if h_steps == primary_h else []
        horizons_report[str(h_steps)] = {
            "horizon_steps": h_steps,
            "horizon_ms": horizon_ms,
            "num_train_samples": int(len(b_train.X_tabular)),
            "num_val_samples": int(len(b_val.X_tabular)),
            "num_test_samples": int(len(b_test.X_tabular)),
            "tasks": task_results,
            "ablation_study": ablation,
        }

    metadata = {
        "model_version": "1.0.0",
        "random_seed": seed,
        "dt_s": dt_s,
        "history_steps": config.ml.history_steps,
        "primary_horizon_steps": primary_h,
        "primary_horizon_ms": int(round(primary_h * dt_s * 1000.0)),
        "feature_names": b_train.feature_names,
        "sequence_feature_names": b_train.seq_feature_names,
        "splits": {
            "train_trajectories": list(train_df["trajectory_id"].unique()),
            "val_trajectories": list(val_df["trajectory_id"].unique()),
            "test_trajectories": list(test_df["trajectory_id"].unique()),
        },
        "target_definitions": {
            "degradation": "1 if snr_proxy_db < 10 dB or rms_delay_spread > 200 ns or outage or sharp NLoS drop at t+h",
            "outage": "1 if no path detected or snr_proxy_db < 0 dB at t+h",
            "link_quality": "Normalized SNR proxy [0,1] over [-5, +35] dB at t+h",
            "los_to_nlos": "1 if los_available(t)==True and LoS is lost within (t, t+h]",
            "future_snr_db": "SNR proxy (dB) at t+h",
            "future_delay_spread_ns": "RMS delay spread (ns) at t+h",
        },
        "tasks": saved_metadata_tasks,
    }

    eval_report = {
        "model_version": "1.0.0",
        "primary_horizon_steps": primary_h,
        "dt_s": dt_s,
        "splits": metadata["splits"],
        "horizons": horizons_report,
    }

    save_dir.mkdir(parents=True, exist_ok=True)
    with (save_dir / "model_metadata.json").open("w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)
    with (save_dir / "evaluation_report.json").open("w", encoding="utf-8") as f:
        json.dump(eval_report, f, indent=2)

    plot_path = _plot_benchmark_summary(eval_report, PROJECT_ROOT / "models" / "evaluation")
    eval_report["benchmark_plot"] = plot_path
    logger.info("Saved Phase 4 models and evaluation report to %s", save_dir)
    return eval_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Train and evaluate Phase 4 channel predictors.")
    parser.add_argument("--dataset", type=Path, default=None)
    args = parser.parse_args()
    rep = train_and_evaluate(dataset_path=args.dataset)
    p_h = str(rep["primary_horizon_steps"])
    for tname, tdata in rep["horizons"][p_h]["tasks"].items():
        bname = tdata["best_model"]
        print(f"Task {tname}: best={bname} -> test={tdata['models'][bname]['test_metrics']}")


if __name__ == "__main__":
    main()
