
import os
import numpy as np
import matplotlib.pyplot as plt
import sionna.rt as rt

from sionna.rt import (
    PlanarArray,
    Transmitter,
    Receiver,
    PathSolver,
)

TX = [8.5, 21.0, 27.0]

RECEIVERS = {
    "LOS": [44.0, 95.0, 1.5],
    "NLOS": [-11.5, 61.0, 1.5],
}

OUTPUT_DIR = "simulation/outputs"

os.makedirs(OUTPUT_DIR, exist_ok=True)

print("=" * 65)
print("AETHERSENSE - LoS / NLoS CIR COMPARISON")
print("=" * 65)

# 1. Load scene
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

# 2. Add transmitter and receivers
tx = Transmitter(name="gNB", position=TX)
scene.add(tx)

for name, position in RECEIVERS.items():
    scene.add(
        Receiver(
            name=f"{name}_UE",
            position=position
        )
    )

# 3. Calculate multipath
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
    diffraction=False,
    edge_diffraction=False,
    synthetic_array=True,
    seed=42,
)

# 4. Extract CIR
a, tau = paths.cir(
    normalize_delays=False,
    out_type="numpy"
)

valid = np.asarray(paths.valid.numpy(), dtype=bool)

print("\nCIR array shapes")
print("Coefficients:", a.shape)
print("Delays:", tau.shape)
print("Valid mask:", valid.shape)

if a.shape[0] != 2 or tau.shape[0] != 2:
    raise RuntimeError("Unexpected CIR receiver dimensions.")

results = {}

# 5. Extract each receiver's valid paths
for i, name in enumerate(RECEIVERS):

    coefficients = a[i, 0, 0, 0, :, 0]
    delays = tau[i, 0, :]

    mask = valid[i, 0, :]

    coefficients = coefficients[mask]
    delays = delays[mask]

    amplitudes = np.abs(coefficients)
    delays_ns = delays * 1e9

    results[name] = {
        "coefficients": coefficients,
        "amplitudes": amplitudes,
        "delays": delays,
        "delays_ns": delays_ns,
    }

    print(f"\n{name} receiver")
    print("-" * 65)
    print("Position:", RECEIVERS[name])
    print("Valid paths:", len(amplitudes))

    for j, (amp, delay) in enumerate(
        zip(amplitudes, delays_ns)
    ):
        print(
            f"Path {j + 1:02d}: "
            f"Amplitude={amp:.6e}, "
            f"Delay={delay:.3f} ns"
        )

# 6. Save raw CIR data
np.savez(
    os.path.join(OUTPUT_DIR, "los_nlos_cir_comparison.npz"),
    los_coefficients=results["LOS"]["coefficients"],
    los_amplitudes=results["LOS"]["amplitudes"],
    los_delays=results["LOS"]["delays"],
    nlos_coefficients=results["NLOS"]["coefficients"],
    nlos_amplitudes=results["NLOS"]["amplitudes"],
    nlos_delays=results["NLOS"]["delays"],
    tx_position=np.array(TX),
    los_rx_position=np.array(RECEIVERS["LOS"]),
    nlos_rx_position=np.array(RECEIVERS["NLOS"]),
    frequency_hz=28e9,
)

# 7. Plot CIR amplitudes
fig, axes = plt.subplots(2, 1, figsize=(11, 8))

for ax, name in zip(axes, ["LOS", "NLOS"]):

    data = results[name]

    ax.stem(
        data["delays_ns"],
        data["amplitudes"]
    )

    ax.set_title(f"{name} Channel Impulse Response")
    ax.set_xlabel("Propagation Delay (ns)")
    ax.set_ylabel("Path Amplitude")
    ax.grid(True, alpha=0.3)

fig.tight_layout()

plot_path = os.path.join(
    OUTPUT_DIR,
    "los_nlos_cir_comparison.png"
)

fig.savefig(plot_path, dpi=200)
plt.close(fig)

print("\n" + "=" * 65)
print("CIR COMPARISON COMPLETED")
print("=" * 65)
print("Saved: simulation/outputs/los_nlos_cir_comparison.npz")
print("Saved:", plot_path)
