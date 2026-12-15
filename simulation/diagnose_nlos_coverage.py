
import numpy as np
import pandas as pd
import sionna.rt as rt

from pathlib import Path

TX = [8.5, 21.0, 27.0]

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

OUTPUT = Path("simulation/outputs/nlos_depth_diagnostic.csv")
OUTPUT.parent.mkdir(parents=True, exist_ok=True)

print("=" * 65)
print("AETHERSENSE - NLoS PATH RECOVERY DIAGNOSTIC")
print("=" * 65)

scene = rt.load_scene(
    rt.scene.munich,
    merge_shapes=False
)

scene.frequency = 28e9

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

for i, position in enumerate(NLOS_POSITIONS):
    scene.add(
        rt.Receiver(
            name=f"UE_{i + 25:03d}",
            position=position
        )
    )

solver = rt.PathSolver(deterministic=True)

results = []

# Compare the existing baseline with deeper reflection searches.
for depth in [2, 3]:

    print("\n" + "-" * 65)
    print(f"TESTING MAXIMUM REFLECTION DEPTH: {depth}")
    print("-" * 65)

    paths = solver(
        scene=scene,
        max_depth=depth,
        samples_per_src=10000,
        max_num_paths_per_src=100000,
        los=True,
        specular_reflection=True,
        diffuse_reflection=False,
        refraction=False,
        diffraction=False,
        edge_diffraction=False,
        synthetic_array=True,
        seed=42,
    )

    valid = np.asarray(
        paths.valid.numpy(),
        dtype=bool
    )

    recovered = 0

    for i, position in enumerate(NLOS_POSITIONS):

        count = int(np.sum(valid[i, 0, :]))

        if count > 0:
            recovered += 1

        print(
            f"UE_{i + 25:03d} | "
            f"Position={position} | "
            f"Detected paths={count}"
        )

        results.append({
            "receiver_id": f"UE_{i + 25:03d}",
            "x": position[0],
            "y": position[1],
            "z": position[2],
            "max_depth": depth,
            "detected_path_count": count,
            "multipath_detected": count > 0,
        })

    print(
        f"\nReceivers with detected paths: "
        f"{recovered}/{len(NLOS_POSITIONS)}"
    )

df = pd.DataFrame(results)
df.to_csv(OUTPUT, index=False)

print("\n" + "=" * 65)
print("DIAGNOSTIC COMPLETED")
print("=" * 65)

print("\nRecovery summary:")
print(
    df.groupby("max_depth")["multipath_detected"]
    .sum()
)

print("\nSaved:", OUTPUT)
