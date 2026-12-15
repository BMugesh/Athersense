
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
# AETHERSENSE - DIFFRACTION DATASET GENERATOR
# ============================================================

TX_POSITION = [8.5, 21.0, 27.0]
FREQUENCY = 28e9

OUTPUT_DIR = Path("datasets")
OUTPUT_DIR.mkdir(exist_ok=True)

OUTPUT_FILE = OUTPUT_DIR / "multiposition_channel_dataset_diffraction.csv"

LOS_POSITIONS = [
    [x, y, 1.5]
    for x in [24, 34, 44, 54, 64]
    for y in [75, 85, 95, 105, 115]
]

NLOS_POSITIONS = [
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

POSITIONS = LOS_POSITIONS + NLOS_POSITIONS


def configure_scene():
    scene = rt.load_scene(rt.scene.munich, merge_shapes=False)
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

    for i, position in enumerate(POSITIONS):
        scene.add(
            Receiver(
                name=f"UE_{i:04d}",
                position=position,
            )
        )

    return scene


def run_solver(solver, scene, diffraction):
    print(
        "\nRunning propagation solver:",
        "WITH diffraction" if diffraction else "WITHOUT diffraction",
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


def get_valid_mask(paths, rx_index):
    valid = paths.valid.numpy()

    if valid.ndim == 3:
        return valid[rx_index, 0, :]

    raise ValueError(
        f"Unexpected valid-mask shape: {valid.shape}"
    )


def extract_metrics(paths, rx_index, include_interactions=False):
    a, tau = paths.cir(
        normalize_delays=False,
        out_type="numpy",
    )

    coefficients = a[rx_index, 0, 0, 0, :, 0]
    delays = tau[rx_index, 0, :]

    valid = get_valid_mask(paths, rx_index)

    amplitudes = np.abs(coefficients)

    valid = (
        valid
        & np.isfinite(amplitudes)
        & np.isfinite(delays)
        & (amplitudes > 0)
    )

    coefficients = coefficients[valid]
    amplitudes = amplitudes[valid]
    delays = delays[valid]

    result = {
        "path_count": len(amplitudes),
        "diffraction_path_count": 0,
        "first_arrival_ns": np.nan,
        "strongest_amplitude": np.nan,
        "total_channel_power": np.nan,
        "mean_excess_delay_ns": np.nan,
        "rms_delay_spread_ns": np.nan,
        "multipath_detected": bool(len(amplitudes) > 0),
    }

    if len(amplitudes) == 0:
        return result

    power = amplitudes ** 2

    first_arrival = np.min(delays)
    relative_delays = delays - first_arrival

    total_power = np.sum(power)

    mean_excess_delay = np.sum(
        power * relative_delays
    ) / total_power

    rms_delay_spread = np.sqrt(
        np.sum(
            power * (relative_delays - mean_excess_delay) ** 2
        ) / total_power
    )

    result.update({
        "first_arrival_ns": first_arrival * 1e9,
        "strongest_amplitude": np.max(amplitudes),
        "total_channel_power": total_power,
        "mean_excess_delay_ns": mean_excess_delay * 1e9,
        "rms_delay_spread_ns": rms_delay_spread * 1e9,
    })

    if include_interactions:
        interactions = paths.interactions.numpy()

        diffraction_count = 0

        for path_index in np.where(valid)[0]:
            sequence = interactions[:, rx_index, 0, path_index]

            if np.any(sequence == 8):
                diffraction_count += 1

        result["diffraction_path_count"] = diffraction_count

    return result


def run_los_classification(solver, scene):
    print("\nRunning direct LoS classification...")

    paths = solver(
        scene=scene,
        max_depth=0,
        samples_per_src=10000,
        max_num_paths_per_src=100000,
        los=True,
        specular_reflection=False,
        diffuse_reflection=False,
        refraction=False,
        diffraction=False,
        synthetic_array=True,
        seed=42,
    )

    labels = []

    for i in range(len(POSITIONS)):
        mask = get_valid_mask(paths, i)
        labels.append(bool(np.any(mask)))

    return labels


def main():
    print("=" * 65)
    print("AETHERSENSE - DIFFRACTION DATASET GENERATION")
    print("=" * 65)

    print("Total receiver positions:", len(POSITIONS))
    print("LoS grid positions:", len(LOS_POSITIONS))
    print("NLoS candidate positions:", len(NLOS_POSITIONS))

    scene = configure_scene()
    solver = PathSolver(deterministic=True)

    los_labels = run_los_classification(solver, scene)

    baseline_paths = run_solver(
        solver, scene, diffraction=False
    )

    diffraction_paths = run_solver(
        solver, scene, diffraction=True
    )

    rows = []

    print("\nExtracting channel measurements...")

    for i, position in enumerate(POSITIONS):
        baseline = extract_metrics(
            baseline_paths, i
        )

        extended = extract_metrics(
            diffraction_paths,
            i,
            include_interactions=True,
        )

        row = {
            "receiver_id": f"UE_{i:04d}",
            "x": position[0],
            "y": position[1],
            "z": position[2],
            "scenario": "LOS" if los_labels[i] else "NLOS",
            "los_detected": los_labels[i],
        }

        for key, value in baseline.items():
            row[f"baseline_{key}"] = value

        for key, value in extended.items():
            row[f"diffraction_{key}"] = value

        row["path_count_change"] = (
            extended["path_count"] - baseline["path_count"]
        )

        rows.append(row)

        print(
            f"{row['receiver_id']} | "
            f"{row['scenario']} | "
            f"Baseline={baseline['path_count']} | "
            f"Diffraction={extended['path_count']} | "
            f"Diffraction paths={extended['diffraction_path_count']}"
        )

    df = pd.DataFrame(rows)

    df.to_csv(OUTPUT_FILE, index=False)

    print("\n" + "=" * 65)
    print("DATASET GENERATION COMPLETED")
    print("=" * 65)

    print("Dataset:", OUTPUT_FILE)
    print("Shape:", df.shape)

    print("\nLoS/NLoS distribution:")
    print(df["scenario"].value_counts())

    print("\nBaseline receivers with detected paths:",
          df["baseline_multipath_detected"].sum())

    print("Diffraction receivers with detected paths:",
          df["diffraction_multipath_detected"].sum())

    print("Total baseline paths:",
          df["baseline_path_count"].sum())

    print("Total diffraction paths:",
          df["diffraction_path_count"].sum())

    print("Total paths containing diffraction:",
          df["diffraction_diffraction_path_count"].sum())

    print("\nMissing values:", df.isna().sum().sum())

    print("\nSaved successfully.")


if __name__ == "__main__":
    main()
