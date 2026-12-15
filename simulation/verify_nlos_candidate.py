
import numpy as np
import sionna.rt as rt

from sionna.rt import (
    PlanarArray,
    Transmitter,
    Receiver,
    PathSolver,
)

TX = [8.5, 21.0, 27.0]

LOS_RX = [44.0, 95.0, 1.5]
NLOS_RX = [-11.5, 61.0, 1.5]

print("=" * 65)
print("AETHERSENSE - NLoS CANDIDATE VERIFICATION")
print("=" * 65)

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

tx = Transmitter(name="gNB", position=TX)
scene.add(tx)

rx_los = Receiver(
    name="Reference_UE",
    position=LOS_RX
)

rx_candidate = Receiver(
    name="Candidate_UE",
    position=NLOS_RX
)

scene.add(rx_los)
scene.add(rx_candidate)

# --------------------------------------------------
# 1. DIRECT LoS VERIFICATION
# --------------------------------------------------

print("\nSTAGE 1: DIRECT LoS TEST")
print("-" * 65)

solver = PathSolver(deterministic=True)

los_paths = solver(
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

los_valid = np.asarray(
    los_paths.valid.numpy(),
    dtype=bool
)

print("LoS valid mask shape:", los_valid.shape)

receivers = [
    ("Reference UE", LOS_RX),
    ("Candidate UE", NLOS_RX),
]

for i, (name, position) in enumerate(receivers):

    detected = bool(np.any(los_valid[i]))

    print(f"\n{name}: {position}")
    print("Direct path detected:", detected)

    if detected:
        print("Classification: LoS")
    else:
        print("Classification: NO DIRECT PATH")

# --------------------------------------------------
# 2. FULL MULTIPATH TEST
# --------------------------------------------------

print("\nSTAGE 2: FULL MULTIPATH TEST")
print("-" * 65)

solver_full = PathSolver(deterministic=True)

full_paths = solver_full(
    scene=scene,
    max_depth=2,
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

full_valid = np.asarray(
    full_paths.valid.numpy(),
    dtype=bool
)

print("Full path valid mask shape:", full_valid.shape)

for i, (name, position) in enumerate(receivers):

    count = int(np.count_nonzero(full_valid[i]))

    print(f"\n{name}: {position}")
    print("Valid propagation paths:", count)

    if count > 0:
        print("Multipath connectivity: DETECTED")
    else:
        print("Multipath connectivity: NOT DETECTED")

# --------------------------------------------------
# 3. FINAL SUMMARY
# --------------------------------------------------

reference_los = bool(np.any(los_valid[0]))
candidate_los = bool(np.any(los_valid[1]))

reference_full = int(np.count_nonzero(full_valid[0]))
candidate_full = int(np.count_nonzero(full_valid[1]))

print("\n" + "=" * 65)
print("VERIFICATION SUMMARY")
print("=" * 65)

print("Reference direct LoS:", reference_los)
print("Candidate direct LoS:", candidate_los)

print("Reference full paths:", reference_full)
print("Candidate full paths:", candidate_full)

if reference_los and not candidate_los:
    print("\nRESULT: DIRECT LoS DIFFERENCE VERIFIED")

    if candidate_full > 0:
        print("Candidate has alternative propagation paths.")
        print("Promising NLoS multipath candidate.")
    else:
        print("No alternative paths detected yet.")
        print("Further geometry and solver validation required.")

else:
    print("\nRESULT: EXPECTED LoS DIFFERENCE NOT CONFIRMED")
    print("Investigate before selecting this candidate.")

print("=" * 65)
print("VERIFICATION COMPLETED")
print("=" * 65)
