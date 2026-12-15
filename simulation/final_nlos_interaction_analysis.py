
import numpy as np
import pandas as pd

from pathlib import Path

import sionna.rt as rt
from sionna.rt import (
    PlanarArray,
    Transmitter,
    Receiver,
    PathSolver,
)

# ============================================================
# AETHERSENSE - FINAL STATIC PROPAGATION VALIDATION
# ============================================================

TX_POSITION = [8.5, 21.0, 27.0]
FREQUENCY = 28e9

OUTPUT_DIR = Path("datasets")
OUTPUT_DIR.mkdir(exist_ok=True)

OUTPUT_FILE = OUTPUT_DIR / "final_nlos_interaction_power_analysis.csv"

# Focus on the four most interesting NLoS receivers.
TARGETS = {
    "UE_0031": [-31.5, 61.0, 1.5],
    "UE_0032": [-11.5, 61.0, 1.5],
    "UE_0033": [88.5, 1.0, 1.5],
    "UE_0034": [88.5, 21.0, 1.5],
}

ALL_POSITIONS = [
    [x, y, 1.5]
    for x in [24, 34, 44, 54, 64]
    for y in [75, 85, 95, 105, 115]
]

ALL_POSITIONS += [
    [-111.5, 1.0, 1.5],
    [-111.5, 121.0, 1.5],
    [-91.5, -79.0, 1.5],
    [-91.5, 81.0, 1.5],
    [-71.5, -79.0, 1.5],
    [-71.5, 81.0, 1.5],
    [-31.5, 61.0, 1.5],
    [-11.5, 61.0, 1.5],
    [88.5, 1.0, 1.5],
    [88.5, 21.0, 1.5],
    [128.5, -59.0, 1.5],
    [128.5, 21.0, 1.5],
    [128.5, 41.0, 1.5],
]

TARGET_INDICES = {
    name: list(TARGETS.keys()).index(name) + 31
    for name in TARGETS
}


def setup_scene():

    scene = rt.load_scene(
        rt.scene.munich,
        merge_shapes=False,
    )

    scene.frequency = FREQUENCY

    scene.tx_array = PlanarArray(
        num_rows=1,
        num_cols=1,
        vertical_spacing=0.5,
        horizontal_spacing=0.5,
        pattern="iso",
        polarization="V",
    )

    scene.rx_array = PlanarArray(
        num_rows=1,
        num_cols=1,
        vertical_spacing=0.5,
        horizontal_spacing=0.5,
        pattern="iso",
        polarization="V",
    )

    scene.add(
        Transmitter(
            name="gNB",
            position=TX_POSITION,
        )
    )

    for i, position in enumerate(ALL_POSITIONS):
        scene.add(
            Receiver(
                name=f"UE_{i:04d}",
                position=position,
            )
        )

    return scene


def run_propagation(solver, scene, diffraction):

    print(
        "\nRunning:",
        "DIFFRACTION ENABLED" if diffraction
        else "BASELINE - SPECULAR ONLY",
    )

    return solver(
        scene=scene,
        max_depth=2,
        samples_per_src=10000,
        max_num_paths_per_src=100000,
        los=True,
        specular_reflection=True,
        diffuse_reflection=False,
        refraction=False,
        diffraction=diffraction,
        edge_diffraction=False,
        synthetic_array=True,
        seed=42,
    )


def get_interaction_sequence(interactions, rx_index, path_index):

    if interactions.ndim == 4:
        return interactions[:, rx_index, 0, path_index]

    if interactions.ndim == 6:
        return interactions[:, rx_index, 0, 0, 0, path_index]

    raise ValueError(
        f"Unexpected interaction tensor shape: {interactions.shape}"
    )


def analyze_receiver(paths, rx_index, config_name):

    coefficients, delays = paths.cir(
        normalize_delays=False,
        out_type="numpy",
    )

    coefficients = coefficients[
        rx_index, 0, 0, 0, :, 0
    ]

    delays = delays[rx_index, 0, :]

    valid = paths.valid.numpy()

    if valid.ndim == 3:
        valid_mask = valid[rx_index, 0, :]
    else:
        raise ValueError(
            f"Unexpected valid-mask shape: {valid.shape}"
        )

    valid_mask = (
        valid_mask
        & np.isfinite(coefficients)
        & np.isfinite(delays)
        & (np.abs(coefficients) > 0)
    )

    path_indices = np.where(valid_mask)[0]

    coefficients = coefficients[path_indices]
    delays = delays[path_indices]

    amplitudes = np.abs(coefficients)
    powers = amplitudes ** 2

    result = {
        "configuration": config_name,
        "path_count": len(path_indices),
        "diffraction_path_count": 0,
        "non_diffraction_path_count": len(path_indices),
        "total_path_power": np.nan,
        "diffraction_path_power": 0.0,
        "non_diffraction_path_power": np.nan,
        "diffraction_power_fraction_percent": 0.0,
        "first_arrival_ns": np.nan,
        "strongest_amplitude": np.nan,
        "strongest_path_delay_ns": np.nan,
        "rms_delay_spread_ns": np.nan,
    }

    if len(path_indices) == 0:
        return result

    total_power = np.sum(powers)

    first_arrival = np.min(delays)

    mean_excess_delay = np.sum(
        powers * (delays - first_arrival)
    ) / total_power

    rms_delay_spread = np.sqrt(
        np.sum(
            powers * (
                delays - first_arrival - mean_excess_delay
            ) ** 2
        ) / total_power
    )

    strongest_index = np.argmax(amplitudes)

    # Interaction-level path classification.
    diffraction_flags = np.zeros(
        len(path_indices),
        dtype=bool,
    )

    if config_name == "DIFFRACTION":

        interactions = paths.interactions.numpy()

        for j, path_index in enumerate(path_indices):

            sequence = get_interaction_sequence(
                interactions,
                rx_index,
                path_index,
            )

            diffraction_flags[j] = np.any(
                np.asarray(sequence) == 8
            )

    diffraction_power = np.sum(
        powers[diffraction_flags]
    )

    non_diffraction_power = np.sum(
        powers[~diffraction_flags]
    )

    result.update({
        "diffraction_path_count": int(
            np.sum(diffraction_flags)
        ),
        "non_diffraction_path_count": int(
            np.sum(~diffraction_flags)
        ),
        "total_path_power": total_power,
        "diffraction_path_power": diffraction_power,
        "non_diffraction_path_power": non_diffraction_power,
        "diffraction_power_fraction_percent": (
            100.0 * diffraction_power / total_power
        ),
        "first_arrival_ns": first_arrival * 1e9,
        "strongest_amplitude": amplitudes[strongest_index],
        "strongest_path_delay_ns": (
            delays[strongest_index] * 1e9
        ),
        "rms_delay_spread_ns": rms_delay_spread * 1e9,
    })

    return result


def main():

    print("=" * 70)
    print("AETHERSENSE - FINAL STATIC PROPAGATION VALIDATION")
    print("=" * 70)

    print("Frequency:", FREQUENCY / 1e9, "GHz")
    print("Total receiver positions:", len(ALL_POSITIONS))
    print("Target NLoS receivers:", len(TARGETS))

    scene = setup_scene()

    solver = PathSolver(deterministic=True)

    baseline_paths = run_propagation(
        solver,
        scene,
        diffraction=False,
    )

    diffraction_paths = run_propagation(
        solver,
        scene,
        diffraction=True,
    )

    rows = []

    print("\n" + "=" * 70)
    print("INTERACTION-LEVEL ANALYSIS")
    print("=" * 70)

    for receiver_name, position in TARGETS.items():

        rx_index = TARGET_INDICES[receiver_name]

        baseline = analyze_receiver(
            baseline_paths,
            rx_index,
            "BASELINE",
        )

        diffraction = analyze_receiver(
            diffraction_paths,
            rx_index,
            "DIFFRACTION",
        )

        for result in [baseline, diffraction]:

            row = {
                "receiver_id": receiver_name,
                "x": position[0],
                "y": position[1],
                **result,
            }

            rows.append(row)

        print(f"\n{receiver_name} | Position={position}")

        print(
            f"Baseline paths: {baseline['path_count']} | "
            f"Diffraction paths: {diffraction['path_count']}"
        )

        print(
            "Diffraction-containing paths:",
            diffraction["diffraction_path_count"],
        )

        print(
            "Non-diffraction paths:",
            diffraction["non_diffraction_path_count"],
        )

        print(
            "Diffraction path-power fraction:",
            f"{diffraction['diffraction_power_fraction_percent']:.4f}%"
        )

        print(
            "Baseline total path power:",
            f"{baseline['total_path_power']:.8e}"
            if np.isfinite(baseline["total_path_power"])
            else "Unavailable",
        )

        print(
            "Diffraction total path power:",
            f"{diffraction['total_path_power']:.8e}"
        )

        print(
            "First arrival - baseline:",
            f"{baseline['first_arrival_ns']:.3f} ns"
            if np.isfinite(baseline["first_arrival_ns"])
            else "Unavailable",
        )

        print(
            "First arrival - diffraction:",
            f"{diffraction['first_arrival_ns']:.3f} ns"
        )

    df = pd.DataFrame(rows)

    # Build a paired, receiver-level comparison.
    comparison = []

    for receiver_name in TARGETS:

        subset = df[
            df["receiver_id"] == receiver_name
        ].set_index("configuration")

        baseline = subset.loc["BASELINE"]
        diffraction = subset.loc["DIFFRACTION"]

        baseline_power = baseline["total_path_power"]
        diffraction_power = diffraction["total_path_power"]

        if (
            np.isfinite(baseline_power)
            and baseline_power > 0
            and diffraction_power > 0
        ):
            power_change_db = 10 * np.log10(
                diffraction_power / baseline_power
            )
        else:
            power_change_db = np.nan

        comparison.append({
            "receiver_id": receiver_name,
            "baseline_path_count": baseline["path_count"],
            "diffraction_path_count": diffraction["path_count"],
            "diffraction_interaction_paths":
                diffraction["diffraction_path_count"],
            "baseline_total_path_power": baseline_power,
            "diffraction_total_path_power": diffraction_power,
            "total_path_power_change_db": power_change_db,
            "diffraction_power_fraction_percent":
                diffraction["diffraction_power_fraction_percent"],
            "baseline_rms_delay_spread_ns":
                baseline["rms_delay_spread_ns"],
            "diffraction_rms_delay_spread_ns":
                diffraction["rms_delay_spread_ns"],
        })

    comparison_df = pd.DataFrame(comparison)

    df.to_csv(OUTPUT_FILE, index=False)

    comparison_file = (
        OUTPUT_DIR / "final_nlos_receiver_comparison.csv"
    )

    comparison_df.to_csv(
        comparison_file,
        index=False,
    )

    print("\n" + "=" * 70)
    print("FINAL COMPARISON")
    print("=" * 70)

    print(
        comparison_df.to_string(
            index=False,
            float_format=lambda x: f"{x:.6g}",
        )
    )

    print("\n" + "=" * 70)
    print("OUTPUT FILES")
    print("=" * 70)

    print("Detailed report:", OUTPUT_FILE)
    print("Comparison report:", comparison_file)

    print("\nStatic propagation validation completed.")


if __name__ == "__main__":
    main()
