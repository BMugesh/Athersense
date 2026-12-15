
import mitsuba as mi
import sionna.rt as rt

print("=" * 60)
print("AETHERSENSE - INDIVIDUAL GEOMETRY INSPECTION")
print("=" * 60)

scene = rt.load_scene(
    rt.scene.munich,
    merge_shapes=False
)

print("\nScene loaded with merge_shapes=False")
print("Total scene objects:", len(scene.objects))

print("\nObjects near our experiment region")
print("-" * 60)

count = 0

for name, obj in scene.objects.items():

    if not hasattr(obj, "mi_mesh"):
        continue

    bbox = obj.mi_mesh.bbox()

    minimum = bbox.min
    maximum = bbox.max

    # Convert bounding-box coordinates to NumPy arrays
    import numpy as np

    min_xyz = np.array(minimum)
    max_xyz = np.array(maximum)

    # Focus on a useful region around the origin
    near_region = (
        max_xyz[0] >= -100 and min_xyz[0] <= 150
        and max_xyz[1] >= -100 and min_xyz[1] <= 150
    )

    if not near_region:
        continue

    height = max_xyz[2] - min_xyz[2]

    if height < 5:
        continue

    print("\nObject:", name)
    print("Minimum:", min_xyz)
    print("Maximum:", max_xyz)
    print("Height:", round(float(height), 2), "m")
    print("Position:", obj.position)

    count += 1

    if count >= 30:
        break

print("\n" + "=" * 60)
print("Objects displayed:", count)
print("INSPECTION COMPLETED")
print("=" * 60)
