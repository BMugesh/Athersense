import mitsuba as mi
import sionna.rt as rt

print("=" * 60)
print("AETHERSENSE - PHASE 2")
print("SCENE INSPECTION")
print("=" * 60)

print("\nBackend:", mi.variant())

# Load a scene with individual objects preserved
scene = rt.load_scene(
    rt.scene.simple_street_canyon,
    merge_shapes=False
)

print("\nScene loaded successfully!")

print("\nAvailable scene objects:")
print("-" * 60)

for name, obj in scene.objects.items():

    print("\nObject:", name)
    print("Position:", obj.position)
    print("Orientation:", obj.orientation)
    print("Scaling:", obj.scaling)

print("\n" + "=" * 60)
print("SCENE INSPECTION COMPLETED")
print("=" * 60)
