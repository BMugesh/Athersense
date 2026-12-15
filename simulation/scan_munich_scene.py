
import csv
import os
import numpy as np
import sionna.rt as rt

from sionna.rt import (
    PlanarArray,
    Transmitter,
    Receiver,
    PathSolver,
)

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

TX = [8.5, 21.0, 27.0]
RX_HEIGHT = 1.5

SEARCH_RADIUS = 120.0
GRID_SPACING = 20.0

OUTPUT = "simulation/outputs/munich_los_scan.csv"

print("=" * 65)
print("AETHERSENSE - MUNICH LoS SCANNER")
print("=" * 65)

# --------------------------------------------------
# 1. LOAD MUNICH SCENE
# --------------------------------------------------

scene = rt.load_scene(
    rt.scene.munich,
    merge_shapes=False
)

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

# --------------------------------------------------
# 2. IDENTIFY GROUND GEOMETRY
# --------------------------------------------------

ground = scene.objects.get("ground")

if ground is None or not hasattr(ground, "mi_mesh"):
    raise RuntimeError("Munich ground geometry not found.")

ground_bbox = ground.mi_mesh.bbox()

ground_min = np.array(ground_bbox.min, dtype=float)
ground_max = np.array(ground_bbox.max, dtype=float)

print("\nGround bounds:")
print("Minimum:", ground_min)
print("Maximum:", ground_max)

# --------------------------------------------------
# 3. COLLECT OBSTACLE BOUNDING BOXES
# --------------------------------------------------

obstacles = []

for name, obj in scene.objects.items():

    if name == "ground":
        continue

    if not hasattr(obj, "mi_mesh"):
        continue

    try:
        bbox = obj.mi_mesh.bbox()

        minimum = np.array(bbox.min, dtype=float)
        maximum = np.array(bbox.max, dtype=float)

        obstacles.append((name, minimum, maximum))

    except Exception:
        continue

print("\nObstacle meshes:", len(obstacles))

# --------------------------------------------------
# 4. GENERATE RECEIVER GRID
# --------------------------------------------------

x_min = max(TX[0] - SEARCH_RADIUS, ground_min[0])
x_max = min(TX[0] + SEARCH_RADIUS, ground_max[0])

y_min = max(TX[1] - SEARCH_RADIUS, ground_min[1])
y_max = min(TX[1] + SEARCH_RADIUS, ground_max[1])

x_values = np.arange(
    x_min,
    x_max + GRID_SPACING * 0.5,
    GRID_SPACING,
)

y_values = np.arange(
    y_min,
    y_max + GRID_SPACING * 0.5,
    GRID_SPACING,
)

candidates = []
excluded = 0

for x in x_values:
    for y in y_values:

        position = np.array(
            [x, y, RX_HEIGHT],
            dtype=float
        )

        inside_obstacle = False

        for name, minimum, maximum in obstacles:

            if np.all(position >= minimum) and np.all(position <= maximum):
                inside_obstacle = True
                break

        if inside_obstacle:
            excluded += 1
            continue

        candidates.append(position)

print("\nCandidate generation:")
print("Search radius:", SEARCH_RADIUS, "m")
print("Grid spacing:", GRID_SPACING, "m")
print("Candidates excluded by bounding boxes:", excluded)
print("Receiver candidates:", len(candidates))

if not candidates:
    raise RuntimeError("No valid receiver candidates generated.")

# --------------------------------------------------
# 5. ADD TRANSMITTER AND RECEIVERS
# --------------------------------------------------

tx = Transmitter(
    name="gNB",
    position=TX
)

scene.add(tx)

for i, position in enumerate(candidates):

    rx = Receiver(
        name=f"Scan_UE_{i:04d}",
        position=position.tolist()
    )

    scene.add(rx)

# --------------------------------------------------
# 6. RUN LoS-ONLY SOLVER
# --------------------------------------------------

print("\nRunning LoS-only propagation solver...")
print("Number of receivers:", len(candidates))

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

print("Valid mask shape:", valid.shape)

if valid.ndim != 3 or valid.shape[0] != len(candidates):
    raise RuntimeError(
        "Unexpected valid-path dimensions: "
        f"{valid.shape}"
    )

# --------------------------------------------------
# 7. CLASSIFY RECEIVER POSITIONS
# --------------------------------------------------

results = []

los_count = 0
no_los_count = 0

for i, position in enumerate(candidates):

    path_count = int(np.count_nonzero(valid[i]))

    status = "LOS" if path_count > 0 else "NO_DIRECT_PATH"

    if path_count > 0:
        los_count += 1
    else:
        no_los_count += 1

    results.append({
        "receiver_id": i,
        "x": position[0],
        "y": position[1],
        "z": position[2],
        "status": status,
        "valid_path_count": path_count,
    })

# --------------------------------------------------
# 8. SAVE CSV
# --------------------------------------------------

os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)

with open(OUTPUT, "w", newline="") as file:

    writer = csv.DictWriter(
        file,
        fieldnames=[
            "receiver_id",
            "x",
            "y",
            "z",
            "status",
            "valid_path_count",
        ],
    )

    writer.writeheader()
    writer.writerows(results)

# --------------------------------------------------
# 9. SUMMARY
# --------------------------------------------------

print("\n" + "=" * 65)
print("MUNICH LoS SCAN RESULTS")
print("=" * 65)

print("Total candidates:", len(candidates))
print("LoS positions:", los_count)
print("No direct path:", no_los_count)

print("\nPotential NLoS positions:")
print("-" * 65)

for result in results:

    if result["status"] == "NO_DIRECT_PATH":

        print(
            f"UE {result['receiver_id']:04d}: "
            f"[{result['x']:.2f}, "
            f"{result['y']:.2f}, "
            f"{result['z']:.2f}]"
        )

print("\nCSV saved:", OUTPUT)

print("=" * 65)
print("SCAN COMPLETED")
print("=" * 65)
