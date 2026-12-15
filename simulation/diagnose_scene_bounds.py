
import numpy as np
import sionna.rt as rt

print("=" * 65)
print("AETHERSENSE - MUNICH GEOMETRY DIAGNOSTIC")
print("=" * 65)

scene = rt.load_scene(
    rt.scene.munich,
    merge_shapes=False
)

all_min = []
all_max = []

print("\nTotal objects:", len(scene.objects))

print("\nObjects potentially representing ground:")
print("-" * 65)

for name, obj in scene.objects.items():

    if not hasattr(obj, "mi_mesh"):
        continue

    try:
        bbox = obj.mi_mesh.bbox()

        minimum = np.array(bbox.min, dtype=float)
        maximum = np.array(bbox.max, dtype=float)

        all_min.append(minimum)
        all_max.append(maximum)

        name_lower = name.lower()

        if any(word in name_lower for word in [
            "floor", "ground", "terrain", "road",
            "street", "plane"
        ]):
            print("\nObject:", name)
            print("Minimum:", minimum)
            print("Maximum:", maximum)

    except Exception:
        continue

if not all_min:
    raise RuntimeError("No mesh bounding boxes found.")

scene_min = np.min(np.array(all_min), axis=0)
scene_max = np.max(np.array(all_max), axis=0)

print("\n" + "=" * 65)
print("OVERALL SCENE BOUNDS")
print("=" * 65)

print("Minimum XYZ:", scene_min)
print("Maximum XYZ:", scene_max)

print("\nGeometry diagnostic completed.")
