
import os
import sionna.rt as rt

from sionna.rt import (
    PlanarArray,
    Transmitter,
    Receiver,
    PathSolver,
    Camera,
)

TX = [8.5, 21.0, 27.0]
RX = [44.0, 95.0, 1.5]

OUTPUT = "simulation/outputs/munich_los_overview.png"

os.makedirs("simulation/outputs", exist_ok=True)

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
rx = Receiver(name="Drone_UE", position=RX)

scene.add(tx)
scene.add(rx)

tx.look_at(rx)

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

# Explicit camera: no interactive preview required.
camera = Camera(
    position=[26, 58, 220],
    look_at=[26, 58, 0],
)

scene.render_to_file(
    camera=camera,
    filename=OUTPUT,
    paths=paths,
    resolution=[1600, 1000],
    show_devices=True,
    show_orientations=True,
)

print("=" * 60)
print("VISUALIZATION COMPLETED")
print("Saved to:", OUTPUT)
print("=" * 60)
