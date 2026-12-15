import sionna.rt as rt
import numpy as np

TX = np.array([8.5, 21.0, 27.0])
RX = np.array([44.0, 95.0, 1.5])

def segment_intersects_aabb(start, end, box_min, box_max):
    """Return the segment's intersection interval with an AABB."""
    direction = end - start
    t_min, t_max = 0.0, 1.0

    for axis in range(3):
        if abs(direction[axis]) < 1e-12:
            if start[axis] < box_min[axis] or start[axis] > box_max[axis]:
                return None
        else:
            t1 = (box_min[axis] - start[axis]) / direction[axis]
            t2 = (box_max[axis] - start[axis]) / direction[axis]

            t_near = min(t1, t2)
            t_far = max(t1, t2)

            t_min = max(t_min, t_near)
            t_max = min(t_max, t_far)

            if t_min > t_max:
                return None

    return t_min, t_max


print("=" * 65)
print("AETHERSENSE - LoS BUILDING CANDIDATE INSPECTION")
print("=" * 65)

scene = rt.load_scene(rt.scene.munich, merge_shapes=False)

print(f"Scene objects: {len(scene.objects)}")
print(f"TX: {TX}")
print(f"RX: {RX}")

distance = np.linalg.norm(RX - TX)
print(f"TX-RX distance: {distance:.3f} m")

candidates = []

for name, obj in scene.objects.items():
    if not hasattr(obj, "mi_mesh"):
        continue

    bbox = obj.mi_mesh.bbox()
    box_min = np.array(bbox.min, dtype=float)
    box_max = np.array(bbox.max, dtype=float)

    result = segment_intersects_aabb(TX, RX, box_min, box_max)

    if result is not None:
        t_enter, t_exit = result

        candidates.append((
            t_enter,
            t_exit,
            name,
            box_min,
            box_max
        ))

candidates.sort(key=lambda item: item[0])

print("\nObjects whose bounding boxes intersect the TX-RX segment")
print("-" * 65)

if not candidates:
    print("No intersecting bounding boxes found.")
else:
    for t_enter, t_exit, name, box_min, box_max in candidates:
        entry_point = TX + t_enter * (RX - TX)
        exit_point = TX + t_exit * (RX - TX)

        print(f"\nObject: {name}")
        print(f"Entry point: {np.round(entry_point, 3)}")
        print(f"Exit point:  {np.round(exit_point, 3)}")
        print(f"Bounding box min: {np.round(box_min, 3)}")
        print(f"Bounding box max: {np.round(box_max, 3)}")
        print(f"Segment interval: {t_enter:.4f} to {t_exit:.4f}")

print("\n" + "=" * 65)
print(f"Candidate objects found: {len(candidates)}")
print("INSPECTION COMPLETED")
print("=" * 65)