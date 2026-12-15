
import numpy as np
import sionna.rt as rt

from sionna.rt import (
    PlanarArray,
    Transmitter,
    Receiver,
    PathSolver,
)

TX_POSITION = [8.5, 21.0, 27.0]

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

print("=" * 65)
print("AETHERSENSE - DIFFRACTION PATH INSPECTION")
print("=" * 65)

scene = rt.load_scene(rt.scene.munich, merge_shapes=False)
scene.frequency = 28e9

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

for i, position in enumerate(NLOS_POSITIONS):
    scene.add(
        Receiver(
            name=f"UE_{i + 25:04d}",
            position=position,
        )
    )

solver = PathSolver(deterministic=True)

paths = solver(
    scene=scene,
    max_depth=2,
    samples_per_src=10000,
    max_num_paths_per_src=100000,
    los=True,
    specular_reflection=True,
    diffuse_reflection=False,
    refraction=False,
    diffraction=True,
    edge_diffraction=False,
    synthetic_array=True,
    seed=42,
)

valid = paths.valid.numpy()
interactions = paths.interactions.numpy()

# Handle compact and expanded tensor layouts.
def get_valid_mask(rx_index):
    if valid.ndim == 3:
        return valid[rx_index, 0, :]
    return valid[rx_index, 0, 0, 0, :]

def get_interactions(rx_index, path_index):
    if interactions.ndim == 4:
        return interactions[:, rx_index, 0, path_index]
    return interactions[:, rx_index, 0, 0, 0, path_index]

total_diffraction_paths = 0
total_detected_paths = 0

print("\nPath interaction results")
print("-" * 65)

for i, position in enumerate(NLOS_POSITIONS):
    mask = get_valid_mask(i)
    path_indices = np.where(mask)[0]

    diffraction_count = 0
    path_details = []

    for path_index in path_indices:
        sequence = get_interactions(i, path_index)
        sequence = [int(x) for x in sequence if int(x) != 0]

        if 8 in sequence:
            diffraction_count += 1

        path_details.append(sequence)

    total_detected_paths += len(path_indices)
    total_diffraction_paths += diffraction_count

    print(
        f"UE_{i + 25:04d} | "
        f"Total paths={len(path_indices):2d} | "
        f"Diffraction paths={diffraction_count:2d}"
    )

    for j, sequence in enumerate(path_details[:5]):
        labels = {
            1: "SPECULAR",
            2: "DIFFUSE",
            4: "REFRACTION",
            8: "DIFFRACTION",
        }

        description = [
            labels.get(code, f"UNKNOWN({code})")
            for code in sequence
        ]

        print(f"    Path {j + 1}: {' -> '.join(description)}")

    if len(path_details) > 5:
        print(f"    ... and {len(path_details) - 5} more paths")

print("\n" + "=" * 65)
print("INSPECTION SUMMARY")
print("=" * 65)
print("Total detected paths:", total_detected_paths)
print("Paths containing diffraction:", total_diffraction_paths)
print(
    "Diffraction path percentage:",
    f"{100 * total_diffraction_paths / max(total_detected_paths, 1):.2f}%"
)
print("=" * 65)
