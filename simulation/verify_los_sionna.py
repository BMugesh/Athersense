
import numpy as np
import sionna.rt as rt

from sionna.rt import (
    PlanarArray,
    Transmitter,
    Receiver,
    PathSolver,
)

TX = [8.5, 21.0, 27.0]
RX = [44.0, 95.0, 1.5]

print("=" * 65)
print("AETHERSENSE - SIONNA LoS VERIFICATION")
print("=" * 65)

# Load a fresh copy of the Munich scene
scene = rt.load_scene(rt.scene.munich, merge_shapes=False)
scene.frequency = 28e9

# Match the original CIR experiment's antenna configuration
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
rx = Receiver(name="Drone_UE", position=RX)

scene.add(tx)
scene.add(rx)
tx.look_at(rx)

distance = np.linalg.norm(np.array(RX) - np.array(TX))
expected_delay_ns = distance / 299792458.0 * 1e9

print(f"TX-RX distance: {distance:.3f} m")
print(f"Expected direct delay: {expected_delay_ns:.3f} ns")

# Compute ONLY the direct LoS path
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
delays = np.asarray(paths.tau.numpy())

print("\nSolver output")
print("-" * 65)
print("Valid mask shape:", valid.shape)
print("Delay array shape:", delays.shape)
print("Valid LoS paths:", int(np.count_nonzero(valid)))

if np.any(valid):
    valid_delays_ns = delays[valid] * 1e9

    print("\nLoS path delay(s):")
    for delay in valid_delays_ns:
        print(f"{delay:.3f} ns")

    print("\nRESULT: LoS PATH DETECTED")
    print("The direct propagation path is available.")
else:
    print("\nRESULT: NO LoS PATH FOUND")
    print("The direct propagation path is blocked or unavailable.")

print("\n" + "=" * 65)
print("VERIFICATION COMPLETED")
print("=" * 65)
