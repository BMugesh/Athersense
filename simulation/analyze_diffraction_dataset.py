
import pandas as pd
import numpy as np

INPUT = "datasets/multiposition_channel_dataset_diffraction.csv"

df = pd.read_csv(INPUT)

print("=" * 70)
print("AETHERSENSE - DIFFRACTION CHANNEL ANALYSIS")
print("=" * 70)

for scenario in ["LOS", "NLOS"]:
    subset = df[df["scenario"] == scenario]

    print(f"\n{'=' * 20} {scenario} {'=' * 20}")

    for config in ["baseline", "diffraction"]:
        paths = subset[f"{config}_path_count"]
        detected = subset[f"{config}_multipath_detected"]

        print(f"\n{config.upper()}")
        print("Receivers:", len(subset))
        print("Receivers with paths:", int(detected.sum()))
        print("Total paths:", int(paths.sum()))
        print("Average paths:", round(paths.mean(), 3))

        metrics = [
            f"{config}_strongest_amplitude",
            f"{config}_total_channel_power",
            f"{config}_mean_excess_delay_ns",
            f"{config}_rms_delay_spread_ns",
        ]

        print("\nChannel metrics:")
        print(subset[metrics].mean().to_string())

    # Compare only receivers with measurements in both configurations.
    paired = subset.dropna(
        subset=[
            "baseline_strongest_amplitude",
            "diffraction_strongest_amplitude",
            "baseline_total_channel_power",
            "diffraction_total_channel_power",
        ]
    )

    print("\nPAIRED COMPARISON")
    print("Receivers with valid measurements in both:", len(paired))

    if len(paired):
        baseline_power = paired["baseline_total_channel_power"].to_numpy()
        diffraction_power = paired["diffraction_total_channel_power"].to_numpy()

        valid = (
            np.isfinite(baseline_power)
            & np.isfinite(diffraction_power)
            & (baseline_power > 0)
            & (diffraction_power > 0)
        )

        if valid.any():
            power_change_db = 10 * np.log10(
                diffraction_power[valid] / baseline_power[valid]
            )

            print("Median total channel power change (dB):",
                  round(float(np.median(power_change_db)), 3))

            print("Mean total channel power change (dB):",
                  round(float(np.mean(power_change_db)), 3))

print("\n" + "=" * 70)
print("NEWLY RECOVERED RECEIVERS")
print("=" * 70)

recovered = df[
    (df["baseline_path_count"] == 0)
    & (df["diffraction_path_count"] > 0)
]

print(recovered[
    ["receiver_id", "x", "y",
     "baseline_path_count", "diffraction_path_count",
     "diffraction_diffraction_path_count"]
].to_string(index=False))

print("\nAnalysis completed.")

