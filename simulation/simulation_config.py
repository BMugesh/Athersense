"""Configuration models and loader for AetherSense simulation and control."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "default_config.json"


@dataclass
class GnbConfig:
    gnb_id: str
    position: List[float]
    look_at: List[float]
    tx_power_dbm: float = 30.0
    array_rows: int = 4
    array_cols: int = 4
    pattern: str = "iso"
    polarization: str = "V"
    is_primary: bool = True


@dataclass
class RxArrayConfig:
    num_rows: int = 1
    num_cols: int = 1
    pattern: str = "iso"
    polarization: str = "V"


@dataclass
class SolverConfig:
    max_depth: int = 2
    samples_per_src: int = 10000
    max_num_paths_per_src: int = 100000
    los: bool = True
    specular_reflection: bool = True
    diffuse_reflection: bool = False
    refraction: bool = False
    diffraction: bool = True
    edge_diffraction: bool = False
    diffraction_lit_region: bool = True
    synthetic_array: bool = True
    seed: int = 42


@dataclass
class LinkBudgetConfig:
    """Configurable link-budget abstraction converting Sionna channel gain to SNR/RSSI proxies.

    Note: Sionna RT channel impulse response coefficients represent dimensionless voltage
    transfer ratios (including free-space path loss and interaction losses), not calibrated
    field measurements. This link budget maps simulated channel gain into an explicit,
    reproducible operational proxy.
    """

    tx_power_dbm: float = 30.0
    rx_antenna_gain_dbi: float = 0.0
    bandwidth_hz: float = 100e6
    noise_figure_db: float = 7.0
    thermal_noise_dbm_per_hz: float = -174.0
    implementation_loss_db: float = 3.0
    snr_degradation_threshold_db: float = 10.0
    snr_outage_threshold_db: float = 0.0
    delay_spread_degradation_ns: float = 200.0
    snr_drop_degradation_db: float = 6.0

    @property
    def noise_floor_dbm(self) -> float:
        import math

        return (
            self.thermal_noise_dbm_per_hz
            + 10.0 * math.log10(self.bandwidth_hz)
            + self.noise_figure_db
        )


@dataclass
class CodebookConfig:
    num_azimuth_beams: int = 8
    num_elevation_beams: int = 2
    azimuth_span_deg: List[float] = field(default_factory=lambda: [-70.0, 70.0])
    elevation_angles_deg: List[float] = field(default_factory=lambda: [95.0, 115.0])

    @property
    def num_beams(self) -> int:
        return self.num_azimuth_beams * self.num_elevation_beams


@dataclass
class SimulationParams:
    default_dt_s: float = 0.25
    smoke_dt_s: float = 0.25
    doppler_substeps: int = 5
    min_clearance_m: float = 1.0


@dataclass
class MlConfig:
    history_steps: int = 4
    horizons_steps: List[int] = field(default_factory=lambda: [1, 2, 4])
    random_seed: int = 42
    lstm_epochs: int = 40
    lstm_hidden_dim: int = 32


@dataclass
class ControllerConfig:
    degradation_prob_threshold: float = 0.45
    reactive_snr_threshold_db: float = 10.0
    beam_switch_cost_db: float = 1.5
    gnb_switch_cost_db: float = 4.0
    hysteresis_db: float = 2.0
    min_dwell_steps: int = 2
    cooldown_steps: int = 3
    critical_snr_db: float = 2.0


@dataclass
class AetherSenseConfig:
    seed: int
    scene_name: str
    merge_shapes: bool
    frequency_hz: float
    bandwidth_hz: float
    num_subcarriers: int
    gnbs: List[GnbConfig]
    rx_array: RxArrayConfig
    solver: SolverConfig
    link_budget: LinkBudgetConfig
    simulation: SimulationParams
    codebook: CodebookConfig
    ml: MlConfig
    controller: ControllerConfig
    raw: Dict[str, Any] = field(default_factory=dict)

    @property
    def primary_gnb(self) -> GnbConfig:
        for g in self.gnbs:
            if g.is_primary:
                return g
        return self.gnbs[0]

    @property
    def backup_gnbs(self) -> List[GnbConfig]:
        primary_id = self.primary_gnb.gnb_id
        return [g for g in self.gnbs if g.gnb_id != primary_id]


def load_config(config_path: Optional[Path] = None) -> AetherSenseConfig:
    """Load AetherSense configuration from JSON file."""
    path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    return AetherSenseConfig(
        seed=int(data["project"]["seed"]),
        scene_name=str(data["scene"]["name"]),
        merge_shapes=bool(data["scene"].get("merge_shapes", False)),
        frequency_hz=float(data["scene"]["frequency_hz"]),
        bandwidth_hz=float(data["scene"]["bandwidth_hz"]),
        num_subcarriers=int(data["scene"].get("num_subcarriers", 64)),
        gnbs=[GnbConfig(**g) for g in data["gnbs"]],
        rx_array=RxArrayConfig(**data["rx_array"]),
        solver=SolverConfig(**data["solver"]),
        link_budget=LinkBudgetConfig(**data["link_budget"]),
        simulation=SimulationParams(**data["simulation"]),
        codebook=CodebookConfig(**data["codebook"]),
        ml=MlConfig(**data["ml"]),
        controller=ControllerConfig(**data["controller"]),
        raw=data,
    )
