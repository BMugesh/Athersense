import sionna.rt as rt

from sionna.rt import (
    PlanarArray,
    Transmitter,
    Receiver,
    PathSolver,
    Camera,
)

TX = [8.5, 21.0, 27.0]
RX = [-11.5, 61.0, 1.5]

OUTPUT = "simulation/outputs/munich_nlos_paths.png"

print("=" * 65)
print("AETHERSENSE - NLoS PATH VISUALIZATION")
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
rx = Receiver(name="NLoS_UE", position=RX)

scene.add(tx)
scene.add(rx)

tx.look_at(rx)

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
    synthetic_array=True,
    seed=42,
)

camera = Camera(
    position=[-150, -100, 120],
    look_at=[26, 58, 14],
)

scene.render_to_file(
    camera=camera,
    filename=OUTPUT,
    paths=paths,
    resolution=[1600, 1000],
    show_devices=True,
    show_orientations=True,
)

print("\nNLoS visualization completed.")
print("Saved to:", OUTPUT)