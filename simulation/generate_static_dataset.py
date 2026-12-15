
import numpy as np
import pandas as pd
import sionna.rt as rt

from pathlib import Path
from scipy.constants import c

TX = [8.5, 21.0, 27.0]
FREQUENCY = 28e9

# Previously verified LoS grid: 5 x 5 = 25 positions
LOS_POSITIONS = [
    [x, y, 1.5]
    for x in [24, 34, 44, 54, 64]
    for y in [75, 85, 95, 105, 115]
]

# Previously identified NLoS candidates: 13 positions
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

OUTPUT = Path("datasets/multiposition_channel_dataset.csv")
OUTPUT.parent.mkdir(parents=True, exist_ok=True)

POSITIONS = LOS_POSITIONS + NLOS_POSITIONS

print("=" * 65)
print("AETHERSENSE - MULTI-POSITION CHANNEL EXPERIMENT")
print("=" * 65)

print("Total receivers:", len(POSITIONS))

# --------------------------------------------------
# 1. Load scene and configure antennas
# --------------------------------------------------

scene = rt.load_scene(
    rt.scene.munich,
    merge_shapes=False
)

scene.frequency = FREQUENCY

scene.tx_array = rt.PlanarArray(
    num_rows=1,
    num_cols=1,
    vertical_spacing=0.5,
    horizontal_spacing=0.5,
    pattern="iso",
    polarization="V",
)

scene.rx_array = rt.PlanarArray(
    num_rows=1,
    num_cols=1,
    vertical_spacing=0.5,
    horizontal_spacing=0.5,
    pattern="iso",
    polarization="V",
)

scene.add(
    rt.Transmitter(
        name="gNB",
        position=TX
    )
)

for i, position in enumerate(POSITIONS):
    scene.add(
        rt.Receiver(
            name=f"UE_{i:03d}",
            position=position
        )
    )

solver = rt.PathSolver(deterministic=True)

# --------------------------------------------------
# 2. Direct LoS classification
# --------------------------------------------------

print("\nRunning direct LoS verification...")

los_paths = solver(
    scene=scene,
    max_depth=0,
    samples_per_src=10000,
    max_num_paths_per_src=100000,
    los=True,
    specular_reflection=False,
    diffuse_reflection=False,
    refraction=False,
    synthetic_array=True,
    seed=42,
)

los_valid = np.asarray(
    los_paths.valid.numpy(),
    dtype=bool
)

los_labels = [
    bool(np.any(los_valid[i]))
    for i in range(len(POSITIONS))
]

print("Direct LoS positions:", sum(los_labels))
print("NLoS positions:", len(los_labels) - sum(los_labels))

# --------------------------------------------------
# 3. Full multipath simulation
# --------------------------------------------------

print("\nRunning full multipath simulation...")

full_paths = solver(
    scene=scene,
    max_depth=2,
    samples_per_src=10000,
    max_num_paths_per_src=100000,
    los=True,
    specular_reflection=True,
    diffuse_reflection=False,
    refraction=False,
    synthetic_array=True,
    seed=42,
)

coefficients, delays = full_paths.cir(
    normalize_delays=False,
    out_type="numpy"
)

valid = np.asarray(
    full_paths.valid.numpy(),
    dtype=bool
)

print("Coefficient shape:", coefficients.shape)
print("Delay shape:", delays.shape)
print("Valid mask shape:", valid.shape)

# --------------------------------------------------
# 4. Extract channel metrics
# --------------------------------------------------

rows = []

for i, position in enumerate(POSITIONS):

    coeff = coefficients[i, 0, 0, 0, :, 0]
    tau = delays[i, 0, :]

    mask = (
        valid[i, 0, :]
        & np.isfinite(np.abs(coeff))
        & np.isfinite(tau)
        & (np.abs(coeff) > 0)
    )

    coeff = coeff[mask]
    tau = tau[mask]

    
    if len(coeff) == 0:

        print(f"No detected paths: UE_{i:03d}")

        rows.append({
            "receiver_id": f"UE_{i:03d}",
            "scenario": "LOS" if los_labels[i] else "NLOS",
            "direct_los": los_labels[i],
            "multipath_detected": False,
            "tx_x": TX[0],
            "tx_y": TX[1],
            "tx_z": TX[2],
            "rx_x": position[0],
            "rx_y": position[1],
            "rx_z": position[2],
            "distance_m": np.linalg.norm(
                np.asarray(position) - np.asarray(TX)
            ),
            "frequency_hz": FREQUENCY,
            "path_count": 0,
            "first_arrival_ns": np.nan,
            "strongest_amplitude": np.nan,
            "mean_excess_delay_ns": np.nan,
            "rms_delay_spread_ns": np.nan,
            "maximum_delay_ns": np.nan,
        })

        continue

    amplitudes = np.abs(coeff)
    powers = amplitudes ** 2
    weights = powers / np.sum(powers)

    first_delay = np.min(tau)
    mean_delay = np.sum(weights * tau)

    rms_delay = np.sqrt(
        np.sum(weights * (tau - mean_delay) ** 2)
    )

    rows.append({
        "receiver_id": f"UE_{i:03d}",
        "scenario": "LOS" if los_labels[i] else "NLOS",
        "direct_los": los_labels[i],
        "multipath_detected": True,
        "tx_x": TX[0],
        "tx_y": TX[1],
        "tx_z": TX[2],
        "rx_x": position[0],
        "rx_y": position[1],
        "rx_z": position[2],
        "distance_m": np.linalg.norm(
            np.asarray(position) - np.asarray(TX)
        ),
        "frequency_hz": FREQUENCY,
        "path_count": len(coeff),
        "first_arrival_ns": first_delay * 1e9,
        "strongest_amplitude": np.max(amplitudes),
        "mean_excess_delay_ns": (
            mean_delay - first_delay
        ) * 1e9,
        "rms_delay_spread_ns": rms_delay * 1e9,
        "maximum_delay_ns": np.max(tau) * 1e9,
    })

# --------------------------------------------------
# 5. Save dataset
# --------------------------------------------------

df = pd.DataFrame(rows)

df.to_csv(OUTPUT, index=False)

print("\n" + "=" * 65)
print("EXPERIMENT COMPLETED")
print("=" * 65)

print("\nScenario distribution:")
print(df["scenario"].value_counts())

print("\nChannel dataset:")
print(df[
    [
        "receiver_id",
        "scenario",
        "path_count",
        "first_arrival_ns",
        "rms_delay_spread_ns",
    ]
].to_string(index=False))

print("\nSaved:", OUTPUT)
print("Total valid receiver records:", len(df))
print("Expected receiver positions:", len(POSITIONS))
print("Carrier frequency:", FREQUENCY / 1e9, "GHz")
