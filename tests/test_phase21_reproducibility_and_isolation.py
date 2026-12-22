"""Phase 21 reproducibility, determinism, split integrity & ground-truth isolation tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from indoor_wifi.environments import list_heldout_layout_ids, list_train_layout_ids
from indoor_wifi.prediction import build_indoor_forecasting_dataset

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_frozen_phase10_scientific_artifact_hashes_intact() -> None:
    manifest_path = PROJECT_ROOT / "simulation" / "outputs" / "phase10_1" / "baseline_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for rel, expected in manifest["sha256"].items():
        if rel.startswith("dashboard/dist/"):
            continue
        fp = PROJECT_ROOT / rel
        assert fp.exists(), f"Missing frozen artifact: {rel}"
        actual = hashlib.sha256(fp.read_bytes()).hexdigest()
        assert actual == expected, f"Hash mismatch for frozen artifact {rel}"


def test_indoor_layout_splits_disjoint_and_deterministic() -> None:
    tr = set(list_train_layout_ids())
    ho = set(list_heldout_layout_ids())
    assert tr.isdisjoint(ho)
    assert len(tr) >= 3 and len(ho) >= 2

    a = build_indoor_forecasting_dataset(layout_ids=("SMART_OFFICE",), seeds=(77,), scenario_types=("SINGLE_PERSON_CROSSING",), steps=16)
    b = build_indoor_forecasting_dataset(layout_ids=("SMART_OFFICE",), seeds=(77,), scenario_types=("SINGLE_PERSON_CROSSING",), steps=16)
    assert len(a) == len(b) > 0
    for ra, rb in zip(a, b):
        assert np.allclose(ra["seq_window"], rb["seq_window"], atol=0.0, rtol=0.0)
        assert ra["y_obs_1000ms"] == rb["y_obs_1000ms"]


def test_indoor_snr_delta_feature_has_no_gt_leakage() -> None:
    """Verify `snr_delta_1` (feature index 11) strictly matches observed noisy SNR differences."""
    recs = build_indoor_forecasting_dataset(
        layout_ids=("LIVING_ROOM",),
        seeds=(99,),
        scenario_types=("SINGLE_PERSON_CROSSING",),
        steps=16,
        noise_std_db=3.0,
        packet_drop_prob=0.0,
    )
    # With high noise_std_db=3.0, observed SNR delta differs from ground-truth SNR delta
    diffs_vs_gt = 0
    for i in range(1, len(recs)):
        if recs[i]["tick"] == recs[i - 1]["tick"] + 1:
            feat_delta = float(recs[i]["tab_features"][11])
            obs_delta = float(recs[i]["cur_obs_snr_db"] - recs[i - 1]["cur_obs_snr_db"])
            gt_delta = float(recs[i]["cur_snr_db"] - recs[i - 1]["cur_snr_db"])
            assert abs(feat_delta - obs_delta) < 1e-6, "snr_delta_1 must equal observed noisy SNR difference!"
            if abs(obs_delta - gt_delta) > 0.2:
                diffs_vs_gt += 1
    assert diffs_vs_gt > 0


def test_phase21_manifest_and_schema_integrity() -> None:
    dm_path = PROJECT_ROOT / "PHASE_21_DATASET_MANIFEST.json"
    if dm_path.exists():
        dm = json.loads(dm_path.read_text(encoding="utf-8"))
        assert dm["real_hardware"] is False
        assert dm["indoor_5ghz_csi"]["layout_split_disjoint"] is True
        assert dm["uav_28ghz"]["train_eval_trajectory_overlap"] == []
