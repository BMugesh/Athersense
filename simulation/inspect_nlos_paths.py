
import numpy as np
import sionna.rt as rt

from sionna.rt import (
    PlanarArray,
    Transmitter,
    Receiver,
    PathSolver,
)

TX = [8.5, 21.0, 27.0]
RX = [-11.5, 61.0, 1.5]

print("=" * 65)
print("AETHERSENSE - NLoS PATH INTERACTION ANALYSIS")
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

scene.add(Transmitter(name="gNB", position=TX))
scene.add(Receiver(name="NLoS_UE", position=RX))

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

valid = np.asarray(paths.valid.numpy(), dtype=bool)
interactions = np.asarray(paths.interactions.numpy())
objects = np.asarray(paths.objects.numpy())
vertices = np.asarray(paths.vertices.numpy())
delays = np.asarray(paths.tau.numpy())

# Map Sionna object IDs to scene object names
object_names = {
    int(obj.object_id): name
    for name, obj in scene.objects.items()
}

interaction_names = {
    0: "NONE",
    1: "SPECULAR_REFLECTION",
    2: "DIFFUSE_REFLECTION",
    3: "DIFFRACTION",
    4: "REFRACTION",
}

print("\nValid path count:", int(valid.sum()))

for path_idx in range(valid.shape[-1]):

    if not valid[0, 0, path_idx]:
        continue

    print("\n" + "-" * 65)
    print(f"PATH {path_idx + 1}")

    print(
        "Delay:",
        f"{delays[0, 0, path_idx] * 1e9:.3f} ns"
    )

    for depth in range(interactions.shape[0]):

        interaction = int(
            interactions[depth, 0, 0, path_idx]
        )

        object_id = int(
            objects[depth, 0, 0, path_idx]
        )

        vertex = vertices[
            depth, 0, 0, path_idx
        ]

        if interaction == 0:
            continue

        name = interaction_names.get(
            interaction,
            f"UNKNOWN_{interaction}"
        )

        object_name = object_names.get(
            object_id,
            "Unknown object"
        )

        print(f"Interaction {depth + 1}: {name}")
        print("Object:", object_name)
        print("Object ID:", object_id)
        print("Interaction point:", vertex)

print("\n" + "=" * 65)
print("PATH ANALYSIS COMPLETED")
print("=" * 65)
