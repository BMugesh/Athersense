"""Unit tests for Phase 8.6 non-destructive SNR DomainCalibration & legacy model retirement."""

from __future__ import annotations

import warnings

import pytest

from models.model_registry import get_legacy_model_status, load_saved_predictor
from network_intelligence.phase8_6.domain_calibration import (
    DEFAULT_CALIBRATION_PATH,
    DomainSnrCalibrator,
)


def test_legacy_model_retirement_registry() -> None:
    st_ds = get_legacy_model_status("future_delay_spread_ns")
    assert st_ds["status"] == "RETIRED"
    st_los = get_legacy_model_status("los_to_nlos")
    assert st_los["status"] == "DEPRECATED_SUPERSEDED"

    with pytest.raises(RuntimeError, match="RETIRED"):
        load_saved_predictor("future_delay_spread_ns", allow_retired=False)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        cand, _, _ = load_saved_predictor("future_delay_spread_ns", allow_retired=True)
        assert cand["kind"] == "sequence"
        assert any(issubclass(w.category, DeprecationWarning) for w in caught)


def test_phase8_6_domain_calibrator_artifact_and_wrapper() -> None:
    assert DEFAULT_CALIBRATION_PATH.exists(), "Run domain_calibration.py first to produce artifact."
    cal = DomainSnrCalibrator.load(DEFAULT_CALIBRATION_PATH)
    assert cal.artifact is not None
    assert set(cal.artifact.train_seeds).isdisjoint(set(cal.artifact.test_seeds))

    raw_mae = cal.artifact.evaluation["heldout_test_metrics"]["raw_frozen_phase8_6"]["mae_db"]
    aff_mae = cal.artifact.evaluation["heldout_test_metrics"]["affine_ridge"]["mae_db"]
    assert aff_mae < raw_mae

    wrapped = cal.wrap_prediction(
        {"valid": True, "predicted_snr_db": 17.5, "blockage_prob": 0.1},
        cur_geom_snr_db=28.0,
        cur_geom_los=True,
    )
    assert wrapped["raw_predicted_snr_db"] == 17.5
    assert wrapped["calibration_applied"] is True
    assert wrapped["calibrated_predicted_snr_db"] > 20.0
    assert wrapped["predicted_snr_db"] == wrapped["calibrated_predicted_snr_db"]

    invalid = cal.wrap_prediction({"valid": False, "predicted_snr_db": None}, cur_geom_snr_db=28.0, cur_geom_los=True)
    assert invalid["calibration_applied"] is False
    assert invalid["calibrated_predicted_snr_db"] is None
