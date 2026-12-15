import numpy as np
import sionna.rt as rt

from sionna.rt import (
    PlanarArray,
    Transmitter,
    Receiver,
    PathSolver,
)

TX = [8.5, 21.0, 27.0]
Z_RX = 1.5

# Scan a 5 x 5 grid around the current receiver location.
X_VALUES = [24, 34, 44, 54, 64]
Y_VALUES = [75, 85, 95, 105, 115]

print("=" * 65)
print("AETHERSENSE - LoS / NLoS POSITION SCAN")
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

tx = Transmitter(name="gNB", position=TX)
scene.add(tx)

positions = []

for x in X_VALUES:
    for y in Y_VALUES:
        position = [float(x), float(y), Z_RX]
        name = f"UE_{x}_{y}"

        rx = Receiver(name=name, position=position)
        scene.add(rx)
        positions.append(position)

print(f"Receiver positions to test: {len(positions)}")

solver = PathSolver(deterministic=True)

paths = solver(
    scene=scene,
    max_depth=0,
    los=True,
    specular_reflection=False,
    diffuse_reflection=False,
    refraction=False,
    diffraction=False,
    edge_diffraction=False,
    synthetic_array=True,
)

valid = np.asarray(paths.valid.numpy(), dtype=bool)

print("\nResults")
print("-" * 65)

# One receiver was added for each position.
for i, position in enumerate(positions):
    has_los = bool(valid[i].any())

    status = "LoS" if has_los else "NO LoS"

    print(
        f"Position {position} -> {status}"
    )

print("\n" + "=" * 65)
print("SCAN COMPLETED")
print("=" * 65)