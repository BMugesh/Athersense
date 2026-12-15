
import numpy as np
import pandas as pd
from pathlib import Path

INPUT = Path("simulation/outputs/los_nlos_cir_comparison.npz")
OUTPUT = Path("datasets/static_channel_baseline.csv")

data = np.load(INPUT)

OUTPUT.parent.mkdir(parents=True, exist_ok=True)


def calculate_metrics(amplitudes, delays):

    power = np.abs(amplitudes) ** 2

    valid = (
        np.isfinite(power)
        & np.isfinite(delays)
        & (power > 0)
    )

    power = power[valid]
    delays = delays[valid]

    if len(power) == 0:
        raise ValueError("No valid paths found")

    weights = power / np.sum(power)

    mean_delay = np.sum(weights * delays)

    rms_delay = np.sqrt(
        np.sum(weights * (delays - mean_delay) ** 2)
    )

    return {
        "path_count": len(power),
        "first_arrival_ns": np.min(delays) * 1e9,
        "strongest_amplitude": np.max(np.sqrt(power)),
        "mean_excess_delay_ns": (
            mean_delay - np.min(delays)
        ) * 1e9,
        "rms_delay_spread_ns": rms_delay * 1e9,
        "maximum_delay_ns": np.max(delays) * 1e9,
    }


rows = []

for label in ["los", "nlos"]:

    metrics = calculate_metrics(
        data[f"{label}_amplitudes"],
        data[f"{label}_delays"],
    )

    position = data[f"{label}_rx_position"]

    rows.append({
        "scenario": label.upper(),
        "tx_x": data["tx_position"][0],
        "tx_y": data["tx_position"][1],
        "tx_z": data["tx_position"][2],
        "rx_x": position[0],
        "rx_y": position[1],
        "rx_z": position[2],
        "frequency_hz": float(data["frequency_hz"]),
        **metrics,
    })


df = pd.DataFrame(rows)

df.to_csv(OUTPUT, index=False)

print("=" * 60)
print("AETHERSENSE - STATIC CHANNEL DATASET")
print("=" * 60)

print(df.to_string(index=False))

print("\nSaved:", OUTPUT)
print("Total scenarios:", len(df))
print("\nDataset generation completed.")
