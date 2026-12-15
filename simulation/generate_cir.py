
import os
import numpy as np
import matplotlib.pyplot as plt
import mitsuba as mi
import sionna.rt as rt

from sionna.rt import (
    PlanarArray,
    Transmitter,
    Receiver,
    PathSolver
)

print("=" * 55)
print("AETHERSENSE - WIRELESS CHANNEL SIMULATION")
print("=" * 55)

# --------------------------------------------------
# 1. Backend
# --------------------------------------------------

print("\nBackend:", mi.variant())

# --------------------------------------------------
# 2. Load environment
# --------------------------------------------------

print("\nLoading Munich environment...")

scene = rt.load_scene(
    rt.scene.munich,
    merge_shapes=True
)

scene.frequency = 28e9

print("Environment loaded successfully.")

# --------------------------------------------------
# 3. Antenna configuration
# --------------------------------------------------

scene.tx_array = PlanarArray(
    num_rows=1,
    num_cols=1,
    vertical_spacing=0.5,
    horizontal_spacing=0.5,
    pattern="iso",
    polarization="V"
)

scene.rx_array = PlanarArray(
    num_rows=1,
    num_cols=1,
    vertical_spacing=0.5,
    horizontal_spacing=0.5,
    pattern="iso",
    polarization="V"
)

# --------------------------------------------------
# 4. Transmitter and receiver
# --------------------------------------------------

tx = Transmitter(
    name="gNB",
    position=[8.5, 21, 27]
)

rx = Receiver(
    name="Drone_UE",
    position=[44, 95, 1.5]
)

scene.add(tx)
scene.add(rx)

tx.look_at(rx)

print("\nTransmitter:", tx.position)
print("Receiver:", rx.position)

# --------------------------------------------------
# 5. Calculate propagation paths
# --------------------------------------------------

solver = PathSolver()

print("\nCalculating propagation paths...")

paths = solver(
    scene=scene,
    max_depth=2,
    samples_per_src=10000,
    max_num_paths_per_src=100000,
    los=True,
    specular_reflection=True,
    diffuse_reflection=False,
    refraction=False,
    synthetic_array=True,
    seed=42
)

print("Propagation paths calculated successfully.")

# --------------------------------------------------
# 6. Extract CIR
# --------------------------------------------------

a, tau = paths.cir(
    normalize_delays=False,
    out_type="numpy"
)

print("\nCIR coefficient shape:", a.shape)
print("CIR delay shape:", tau.shape)

# --------------------------------------------------
# 7. Extract single link data
# --------------------------------------------------

# a shape:   (1, 1, 1, 1, num_paths, 1)
# tau shape: (1, 1, num_paths)

coefficients = a[0, 0, 0, 0, :, 0]
delays = tau[0, 0, :]

# Verify that extracted arrays have matching lengths
if len(coefficients) != len(delays):
    raise ValueError(
        "CIR coefficient and delay counts do not match."
    )

amplitudes = np.abs(coefficients)
delays_ns = delays * 1e9

# Remove invalid/zero-amplitude paths
valid = (
    np.isfinite(amplitudes)
    & np.isfinite(delays_ns)
    & (amplitudes > 0)
)

coefficients = coefficients[valid]
amplitudes = amplitudes[valid]
delays = delays[valid]
delays_ns = delays_ns[valid]

print("\n" + "-" * 45)
print("CIR RESULTS")
print("-" * 45)

print("Valid propagation paths:", len(amplitudes))
print("Path amplitudes:", amplitudes)
print("Propagation delays (ns):", delays_ns)

# --------------------------------------------------
# 8. Create output directory
# --------------------------------------------------

output_dir = os.path.join(
    "simulation",
    "outputs"
)

os.makedirs(output_dir, exist_ok=True)

# --------------------------------------------------
# 9. Save CIR data
# --------------------------------------------------

output_file = os.path.join(
    output_dir,
    "first_cir.npz"
)

np.savez_compressed(
    output_file,
    coefficients=coefficients,
    delays=delays,
    amplitudes=amplitudes,
    delays_ns=delays_ns
)

print("\nCIR data saved:", output_file)

# --------------------------------------------------
# 10. Visualize CIR
# --------------------------------------------------

plt.figure(figsize=(10, 5))

plt.stem(
    delays_ns,
    amplitudes
)

plt.title(
    "AetherSense - Channel Impulse Response"
)

plt.xlabel("Propagation Delay (ns)")
plt.ylabel("Path Amplitude")

plt.grid(True, alpha=0.3)
plt.tight_layout()

image_file = os.path.join(
    output_dir,
    "first_cir.png"
)

plt.savefig(
    image_file,
    dpi=200
)

print("CIR visualization saved:", image_file)

plt.show()

# --------------------------------------------------
# 11. Completion
# --------------------------------------------------

print("\n" + "=" * 55)
print("AETHERSENSE CIR GENERATION COMPLETED")
print("=" * 55)
