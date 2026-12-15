"""Phase 8.1 Sensing Configuration integrated with existing AetherSenseConfig."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from simulation.simulation_config import AetherSenseConfig, GnbConfig, load_config

C_LIGHT = 299_792_458.0


@dataclass
class SensingWaveformConfig:
    """Physical OFDM radar waveform & noise parameters (Phase 8.0 baseline)."""

    carrier_frequency_hz: float = 28.0e9
    bandwidth_hz: float = 100.0e6
    subcarrier_spacing_hz: float = 240.0e3
    num_subcarriers: int = 416
    num_pulses: int = 256
    pri_s: float = 60.0e-6
    noise_figure_db: float = 7.0
    thermal_noise_dbm_per_hz: float = -174.0
    implementation_loss_db: float = 3.0

    @property
    def wavelength_m(self) -> float:
        return C_LIGHT / self.carrier_frequency_hz

    @property
    def range_resolution_m(self) -> float:
        return C_LIGHT / (2.0 * self.bandwidth_hz)

    @property
    def unambiguous_range_m(self) -> float:
        return C_LIGHT / (2.0 * self.subcarrier_spacing_hz)

    @property
    def cpi_duration_s(self) -> float:
        return float(self.num_pulses) * self.pri_s

    @property
    def velocity_resolution_mps(self) -> float:
        return self.wavelength_m / (2.0 * self.cpi_duration_s)

    @property
    def unambiguous_velocity_mps(self) -> float:
        return self.wavelength_m / (4.0 * self.pri_s)

    @property
    def noise_floor_dbm(self) -> float:
        return (
            self.thermal_noise_dbm_per_hz
            + 10.0 * math.log10(self.bandwidth_hz)
            + self.noise_figure_db
        )


@dataclass
class SensingTargetSpec:
    """Configuration for a single sensing target."""

    target_id: str
    target_model: str = "uav-small-size"  # uav-small-size | uav-large-size | constant-rcs
    sigma_m2: float = 0.1  # used only for constant-rcs
    xpr_db: Optional[float] = None
    length_m: Optional[float] = None
    width_m: Optional[float] = None
    height_m: Optional[float] = None


@dataclass
class SensingSolverConfig:
    """Sionna RT RCSSolver & clutter PathSolver execution parameters."""

    max_depth: int = 1
    samples_per_sp: int = 10000
    buffer_size_per_sp: int = 100000
    los: bool = True
    specular_reflection: bool = True
    refraction: bool = False
    synthetic_array: bool = True
    include_static_clutter: bool = True
    clutter_max_depth: int = 1
    clutter_samples_per_src: int = 10000
    seed: int = 42


@dataclass
class SensingConfig:
    """Complete Phase 8.1 sensing configuration anchored to AetherSenseConfig."""

    base_config: AetherSenseConfig
    sensing_gnb: GnbConfig
    waveform: SensingWaveformConfig = field(default_factory=SensingWaveformConfig)
    solver: SensingSolverConfig = field(default_factory=SensingSolverConfig)
    dt_s: float = 0.25
    seed: int = 42
    min_clearance_m: float = 1.0
    backend_device: str = "cuda_ad_mono_polarized"


def load_sensing_config(
    base_config_path: Optional[Path] = None,
    bandwidth_hz: Optional[float] = None,
    include_static_clutter: bool = True,
) -> SensingConfig:
    """Construct SensingConfig directly from existing configs/default_config.json."""
    base_cfg = load_config(base_config_path)
    primary = base_cfg.primary_gnb
    wf = SensingWaveformConfig(
        carrier_frequency_hz=base_cfg.frequency_hz,
        bandwidth_hz=bandwidth_hz if bandwidth_hz is not None else base_cfg.bandwidth_hz,
        subcarrier_spacing_hz=240.0e3,
        num_subcarriers=416,
        num_pulses=256,
        pri_s=60.0e-6,
        noise_figure_db=base_cfg.link_budget.noise_figure_db,
        thermal_noise_dbm_per_hz=base_cfg.link_budget.thermal_noise_dbm_per_hz,
        implementation_loss_db=base_cfg.link_budget.implementation_loss_db,
    )
    slv = SensingSolverConfig(
        include_static_clutter=include_static_clutter,
        seed=base_cfg.solver.seed,
    )
    return SensingConfig(
        base_config=base_cfg,
        sensing_gnb=primary,
        waveform=wf,
        solver=slv,
        dt_s=base_cfg.simulation.default_dt_s,
        seed=base_cfg.seed,
        min_clearance_m=base_cfg.simulation.min_clearance_m,
    )
