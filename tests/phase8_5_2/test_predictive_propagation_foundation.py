"""Stage H tests: Leakage-free predictive propagation dataset, provenance, and baseline predictors."""

from __future__ import annotations

from pathlib import Path

from network_intelligence.phase8_5.propagation import (
    build_propagation_dataset,
    train_and_evaluate_baselines,
)


def test_propagation_dataset_schema_provenance_and_zero_leakage(tmp_path: Path):
    df, manifest = build_propagation_dataset(out_dir=tmp_path, horizon_steps=4)
    assert len(df) > 200
    assert manifest["leakage_checks"]["duplicate_session_seq_rows"] == 0
    assert manifest["leakage_checks"]["train_heldout_trajectory_overlap"] == []

    required_cols = {
        "session_id",
        "trajectory_id",
        "split",
        "sequence_id",
        "timestamp_s",
        "entity_id",
        "gnb_id",
        "environment_version",
        "geom_los",
        "target_geom_nlos_next_1s",
        "target_rf_snr_db_next",
        "label_provenance",
        "missing_rf_label",
        "missing_prev_rf",
    }
    assert required_cols.issubset(set(df.columns))

    # Rows with missing_rf_label == True MUST have null target_rf_snr_db_next (never synthesized from geom)
    geom_only = df[df["missing_rf_label"] == True]  # noqa: E712
    assert len(geom_only) > 0
    assert geom_only["target_rf_snr_db_next"].isna().all()


def test_propagation_baselines_vs_persistence_and_runtime_isolation(tmp_path: Path):
    df, _ = build_propagation_dataset(out_dir=tmp_path, horizon_steps=4)
    results = train_and_evaluate_baselines(df=df, out_dir=tmp_path)

    assert results["runtime_control_injected"] is False
    vis_eval = {m["model"]: m for m in results["visibility_blockage_1s_eval"]}
    assert "Persistence (1 - current_geom_los)" in vis_eval
    assert "LogisticRegression" in vis_eval
    assert "CalibratedRandomForest" in vis_eval

    # Learned interpretable baselines beat Persistence ROC-AUC / PR-AUC & calibration on unseen trajectories
    assert vis_eval["LogisticRegression"]["roc_auc"] > vis_eval["Persistence (1 - current_geom_los)"]["roc_auc"]
    assert vis_eval["CalibratedRandomForest"]["brier_score"] <= vis_eval["Persistence (1 - current_geom_los)"]["brier_score"]

    # Held-out untouched scenario evaluation exists
    held = {m["model"]: m for m in results["heldout_scenario_geom_eval"]}
    assert held["Heldout_LogisticRegression"]["roc_auc"] >= 0.85

    # Continuous RF SNR regression beats persistence RMSE using genuine Sionna labels
    rf_eval = {m["model"]: m for m in results["verified_rf_snr_1s_eval"]}
    assert rf_eval["Ridge (Geom + Past Verified SNR)"]["rmse_db"] < rf_eval["Persistence (prev_verified_snr_db)"]["rmse_db"]
