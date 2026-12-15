"""Bistatic sensing configuration anchored to gNB_primary (TX) and gNB_backup (RX)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from sensing.config import SensingConfig, SensingSolverConfig, SensingWaveformConfig, load_sensing_config
from simulation.simulation_config import AetherSenseConfig, GnbConfig


@dataclass
class BistaticConfig:
    """Dual-node sensing configuration (gNB_primary TX + mono RX, gNB_backup bi RX)."""

    base_config: AetherSenseConfig
    tx_gnb: GnbConfig
    mono_rx_gnb: GnbConfig
    bistatic_rx_gnb: GnbConfig
    waveform: SensingWaveformConfig = field(default_factory=SensingWaveformConfig)
    solver: SensingSolverConfig = field(default_factory=SensingSolverConfig)
    dt_s: float = 0.25
    seed: int = 42
    min_clearance_m: float = 1.0


def load_bistatic_config(
    base_config_path: Optional[Path] = None,
    max_depth: int = 2,
    include_static_clutter: bool = True,
) -> BistaticConfig:
    """Construct BistaticConfig directly from existing configs/default_config.json."""
    mono_cfg: SensingConfig = load_sensing_config(
        base_config_path=base_config_path,
        include_static_clutter=include_static_clutter,
    )
    base = mono_cfg.base_config
    primary = base.primary_gnb
    backups = base.backup_gnbs
    if not backups:
        raise ValueError("Bistatic sensing requires at least one backup gNB in config.")
    backup = backups[0]

    slv = SensingSolverConfig(
        max_depth=int(max_depth),
        samples_per_sp=mono_cfg.solver.samples_per_sp,
        buffer_size_per_sp=mono_cfg.solver.buffer_size_per_sp,
        los=True,
        specular_reflection=True,
        refraction=False,
        synthetic_array=True,
        include_static_clutter=include_static_clutter,
        clutter_max_depth=1,
        clutter_samples_per_src=mono_cfg.solver.clutter_samples_per_src,
        seed=mono_cfg.solver.seed,
    )
    return BistaticConfig(
        base_config=base,
        tx_gnb=primary,
        mono_rx_gnb=primary,
        bistatic_rx_gnb=backup,
        waveform=mono_cfg.waveform,
        solver=slv,
        dt_s=mono_cfg.dt_s,
        seed=mono_cfg.seed,
        min_clearance_m=mono_cfg.min_clearance_m,
    )
