"""Centralized Phase 13 dual-domain scenario catalogue for AetherSense.

Unifies metadata for:
- Domain A (Urban UAV 28 GHz mmWave): D1_OPEN_ENVIRONMENT .. D8_COMBINED_ADVERSE
- Domain B (Indoor Wi-Fi 5 GHz CSI): 8 scenario types across 5 room layouts
  (3 training/in-domain + 2 held-out evaluation layouts)

All scenarios are strictly simulation-only. Outputs carry provenance metadata
and deterministic seeds.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from indoor_wifi.environments import MATERIALS_5GHZ, build_all_layouts
from network_intelligence.phase9_4.scenarios import ALL_SCENARIOS_D1_D8

UAV_SCENARIO_DESCRIPTIONS: Dict[str, Dict[str, Any]] = {
    "D1_OPEN_ENVIRONMENT": {
        "description": "Open Munich plaza clear LoS baseline with relaxed gNB capacity.",
        "obstruction": "none",
        "mobility": "plaza_patrol_nominal",
        "noise_interference": {"isac_pos_noise_m": "nominal", "gnss_dropout": False, "clutter": False},
        "expected_behavior": "Zero outages, zero unnecessary handovers, high SNR floor.",
    },
    "D2_URBAN_OBSTRUCTION": {
        "description": "Munich 3D multi-prism buildings & street-canyon crossings (max_drones=2).",
        "obstruction": "static_urban_buildings",
        "mobility": "street_canyon_crossings",
        "noise_interference": {"isac_pos_noise_m": "nominal", "gnss_dropout": False, "clutter": False},
        "expected_behavior": "Proactive/cooperative handover avoids building shadows and capacity violations.",
    },
    "D3_DYNAMIC_OBSTRUCTION": {
        "description": "Moving 3D shutter obstacle (DYN_SHUTTER_01) crossing gNB_primary LoS corridor (ticks 5-15).",
        "obstruction": "dynamic_box_DYN_SHUTTER_01",
        "mobility": "urban_dynamic",
        "noise_interference": {"isac_pos_noise_m": "nominal", "gnss_dropout": False, "clutter": False},
        "expected_behavior": "Dynamic visibility kernel updates env_version and triggers safe avoidance handover.",
    },
    "D4_DENSE_NETWORK": {
        "description": "Contested urban fleet with gNB_primary capped at max_drones=1 (capacity bottleneck).",
        "obstruction": "static_urban_buildings",
        "mobility": "urban_contested",
        "noise_interference": {"isac_pos_noise_m": "nominal", "gnss_dropout": False, "clutter": False},
        "expected_behavior": "Global optimizer enforces capacity and lifts worst-case UAV SNR / fairness.",
    },
    "D5_SUDDEN_LINK_DEGRADATION": {
        "description": "Rapidly approaching blocker (DYN_SUDDEN_BLOCKER) closing across gNB_primary ray (ticks 2-14).",
        "obstruction": "dynamic_box_DYN_SUDDEN_BLOCKER",
        "mobility": "sudden_blockage_approach",
        "noise_interference": {"isac_pos_noise_m": "nominal", "gnss_dropout": False, "clutter": False},
        "expected_behavior": "Tests short-horizon reaction and predictive lead time under rapid onset.",
    },
    "D6_GNB_OUTAGE": {
        "description": "Scheduled gNB_primary outage + staggered dual outage + recovery.",
        "obstruction": "static_urban_buildings",
        "mobility": "urban_failover",
        "noise_interference": {"isac_pos_noise_m": "nominal", "gnb_outage": True},
        "expected_behavior": "Emergency failover maintains zero outages vs severe STATIC outages.",
    },
    "D7_SENSOR_DEGRADATION": {
        "description": "Partial fleet onboard GNSS/IMU + nearby ISAC dropout (ticks 6-12) with clutter ghosts.",
        "obstruction": "static_urban_buildings",
        "mobility": "urban_degraded_sensing",
        "noise_interference": {"gnss_dropout": True, "isac_dropout": True, "clutter_every_ticks": 3},
        "expected_behavior": "Cooperative EKF/CI fusion preserves tracking when single-node sensors fail.",
    },
    "D8_COMBINED_ADVERSE": {
        "description": "Simultaneous urban occlusion + moving blocker + dense capacity + sensor dropout + gNB outage.",
        "obstruction": "static_plus_dynamic_DYN_ADV_SHIELD",
        "mobility": "urban_adverse_combined",
        "noise_interference": {"gnss_dropout": True, "clutter": True, "gnb_outage": True},
        "expected_behavior": "Full AetherSense eliminates outages and avoidable capacity violations vs baselines.",
    },
}

INDOOR_SCENARIO_DESCRIPTIONS: Dict[str, Dict[str, Any]] = {
    "EMPTY_ROOM": {
        "description": "Zero human actors present; baseline for movement-detector false-positive rate and noise floor.",
        "occupancy_count": 0,
        "obstruction": "static_walls_and_furniture_only",
        "mobility": "none",
    },
    "SINGLE_PERSON_CROSSING": {
        "description": "One person walking repeatedly across primary AP-client corridors (transient Fresnel shadowing).",
        "occupancy_count": 1,
        "obstruction": "dynamic_human_body_fresnel",
        "mobility": "waypoint_loop_1.2_to_1.7_mps",
    },
    "MULTI_PERSON": {
        "description": "Three people moving simultaneously along intersecting indoor corridors.",
        "occupancy_count": 3,
        "obstruction": "overlapping_human_body_fresnel",
        "mobility": "3_actor_crossing_0.95_to_1.6_mps",
    },
    "STATIONARY_PERSON": {
        "description": "One stationary person standing inside the central link corridor (persistent shadowing).",
        "occupancy_count": 1,
        "obstruction": "persistent_static_human_shadow",
        "mobility": "stationary",
    },
    "SUDDEN_BLOCKAGE": {
        "description": "One person entering rapidly (1.9 m/s) and stopping directly in front of the primary receiver.",
        "occupancy_count": 1,
        "obstruction": "rapid_onset_human_blockage",
        "mobility": "wait_then_approach_stop",
    },
    "DOOR_OBSTRUCTION": {
        "description": "Dynamic sliding metal partition/door closing across the room mid-episode with a crossing subject.",
        "occupancy_count": 1,
        "obstruction": "dynamic_metal_door_plus_human",
        "mobility": "crossing_plus_sliding_door",
    },
    "AP_DEGRADATION": {
        "description": "Scheduled primary AP transmit-power drop (-18 dB) and temporary outage (-35 dB / unavailable).",
        "occupancy_count": 1,
        "obstruction": "human_plus_ap_power_fault",
        "mobility": "crossing_with_ap_fault_schedule",
    },
    "DENSE_OCCUPANCY": {
        "description": "Five simultaneous moving subjects creating heavy multipath and EKF tracking stress.",
        "occupancy_count": 5,
        "obstruction": "dense_multi_body_shadowing",
        "mobility": "5_actor_crossing_0.95_to_1.65_mps",
    },
}


def build_scenario_catalogue() -> Dict[str, Any]:
    """Assemble the complete centralized dual-domain scenario catalogue."""
    uav_entries: List[Dict[str, Any]] = []
    for sid in ALL_SCENARIOS_D1_D8:
        meta = UAV_SCENARIO_DESCRIPTIONS[sid]
        uav_entries.append(
            {
                "scenario_id": sid,
                "domain": "URBAN_UAV_28GHZ",
                "provenance": "SIMULATED_3D_MUNICH_MESH_AND_SIONNA_RT_CACHE",
                "real_hardware": False,
                "description": meta["description"],
                "environment": {
                    "scene": "munich",
                    "mesh_version": "munich-mesh-2366m-38934t-711df398abe1",
                    "carrier_freq_ghz": 28.0,
                    "bandwidth_mhz": 100.0,
                    "num_subcarriers": 64,
                    "gnb_beam_codebook_size": 16,
                },
                "mobility": meta["mobility"],
                "obstruction": meta["obstruction"],
                "noise_and_interference": meta["noise_interference"],
                "default_seed_block": [2001, 2030],
                "demo_seed": 2026,
                "dt_s": 0.25,
                "default_steps": 20,
                "duration_s": 5.0,
                "expected_outputs": [
                    "per_uav_snr_db",
                    "fused_tracks",
                    "phase8_6_predictions",
                    "fleet_optimization",
                    "safety_gate_decisions",
                    "counterfactual_verifications",
                ],
                "evaluation_metrics": [
                    "mean_snr_db",
                    "p10_snr_db",
                    "min_snr_db",
                    "worst_case_uav_mean_snr_db",
                    "outage_entity_ticks",
                    "capacity_violations",
                    "jains_fairness",
                    "handovers",
                    "tick_latency_p95_ms",
                ],
                "expected_behavior": meta["expected_behavior"],
            }
        )

    layouts = build_all_layouts()
    indoor_entries: List[Dict[str, Any]] = []
    for sid, meta in INDOOR_SCENARIO_DESCRIPTIONS.items():
        indoor_entries.append(
            {
                "scenario_id": sid,
                "domain": "INDOOR_WIFI_5GHZ_CSI",
                "provenance": "SIMULATED_INDOOR_WIFI_CSI",
                "real_hardware": False,
                "description": meta["description"],
                "supported_layouts": list(layouts.keys()),
                "train_layouts": [k for k, v in layouts.items() if not v.is_heldout_layout],
                "heldout_unseen_layouts": [k for k, v in layouts.items() if v.is_heldout_layout],
                "wireless": {
                    "carrier_freq_ghz": 5.2,
                    "bandwidth_mhz": 20.0,
                    "num_subcarriers": 30,
                    "multipath_model": "direct_plus_single_bounce_image_source_wall_reflections",
                    "materials_5ghz": {
                        k: {"penetration_loss_db": v.penetration_loss_db, "reflection_coeff": v.reflection_coeff}
                        for k, v in MATERIALS_5GHZ.items()
                    },
                },
                "occupancy_count": meta["occupancy_count"],
                "mobility": meta["mobility"],
                "obstruction": meta["obstruction"],
                "default_noise_and_interference": {
                    "noise_std_db": 0.8,
                    "phase_jitter_rad": 0.04,
                    "packet_drop_prob": 0.03,
                    "delay_prob": 0.05,
                    "interference_dbm": None,
                },
                "default_seed": 2026,
                "dt_s": 0.25,
                "default_steps": 80,
                "duration_s": 20.0,
                "expected_outputs": [
                    "csi_frames_30_subcarriers",
                    "disturbance_detections",
                    "ekf_tracks",
                    "risk_forecasts",
                    "ap_beam_candidates",
                    "safety_gate_decisions",
                    "counterfactual_outcomes",
                ],
                "evaluation_metrics": [
                    "mean_snr_db",
                    "p10_snr_db",
                    "min_snr_db",
                    "pdr",
                    "mean_throughput_mbps",
                    "jains_fairness",
                    "movement_f1",
                    "tracking_rmse_m",
                    "obstruction_f1_250_500_1000ms",
                    "snr_r2_and_mae",
                    "switches",
                ],
            }
        )

    return {
        "catalogue_version": "phase13_scenario_catalogue_v1",
        "simulation_only": True,
        "real_hardware": False,
        "uav_scenario_count": len(uav_entries),
        "indoor_scenario_count": len(indoor_entries),
        "indoor_layout_count": len(layouts),
        "uav_scenarios": uav_entries,
        "indoor_scenarios": indoor_entries,
    }


def write_catalogue(out_path: Path = PROJECT_ROOT / "PHASE_13_SCENARIO_CATALOGUE.json") -> Path:
    cat = build_scenario_catalogue()
    out_path.write_text(json.dumps(cat, indent=2), encoding="utf-8")
    return out_path


if __name__ == "__main__":
    p = write_catalogue()
    print(f"Wrote scenario catalogue to {p}")
