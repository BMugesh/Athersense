"""One-command reproducible runner for the Phase 9.4 7-Act Autonomous Network Demonstration."""

from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from network_intelligence.phase9_4.demonstrator import run_autonomous_7act_demonstration


def main() -> None:
    out_dir = PROJECT_ROOT / "simulation" / "outputs" / "phase9_4"
    res = run_autonomous_7act_demonstration(seed=2026, out_dir=out_dir)
    m = res["full_aethersense_7act_metrics"]
    print("Phase 9.4 7-Act Autonomous Demonstration complete.")
    print(f"  Mean SNR={m['mean_snr_db']} dB, Min SNR={m['min_snr_db']} dB, p10={m['p10_snr_db']} dB")
    print(f"  Outages={m['outage_entity_ticks']}, CapViolations={m['capacity_violations']}, Jain={m['jains_fairness_mean']}")
    print(f"  Decisions logged: {len(res['decision_narratives'])}, artifacts -> {out_dir}")


if __name__ == "__main__":
    main()
