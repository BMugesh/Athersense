"""Offline extractor building Sionna-independent 3D mesh & multi-tier geometry assets."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from simulation.scene_utils import load_munich_scene
from simulation.simulation_config import PROJECT_ROOT

DEFAULT_OUT_DIR = PROJECT_ROOT / "simulation" / "outputs" / "phase8_5_2" / "geometry"


def extract_munich_refined_geometry(
    out_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Extract exact Sionna Munich building triangles into lightweight .npz (no scene mutation)."""
    target_dir = Path(out_dir) if out_dir else DEFAULT_OUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    scene = load_munich_scene(frequency_hz=28e9, merge_shapes=False)

    comp_ids: List[str] = []
    building_ids: List[str] = []
    comp_min_xyz: List[List[float]] = []
    comp_max_xyz: List[List[float]] = []
    comp_tri_start: List[int] = []
    comp_tri_count: List[int] = []

    v0_chunks: List[np.ndarray] = []
    e1_chunks: List[np.ndarray] = []
    e2_chunks: List[np.ndarray] = []
    tri_cursor = 0

    meta_components: List[Dict[str, Any]] = []
    for name, obj in sorted(scene.objects.items()):
        if name.lower() == "ground" or not hasattr(obj, "mi_mesh"):
            continue
        v_buf = obj.mi_mesh.vertex_positions_buffer()
        f_buf = obj.mi_mesh.faces_buffer()
        verts = np.array(v_buf, dtype=np.float64).reshape(-1, 3)
        faces = np.array(f_buf, dtype=np.int64).reshape(-1, 3)
        if len(verts) < 3 or len(faces) == 0:
            continue

        tri_verts = verts[faces]  # (F, 3, 3)
        v0 = tri_verts[:, 0, :]
        e1 = tri_verts[:, 1, :] - v0
        e2 = tri_verts[:, 2, :] - v0

        bbox = obj.mi_mesh.bbox()
        mn = np.array(bbox.min, dtype=np.float64)
        mx = np.array(bbox.max, dtype=np.float64)
        base_name = name.split("-itu_")[0]

        comp_ids.append(name)
        building_ids.append(base_name)
        comp_min_xyz.append([float(mn[0]), float(mn[1]), float(mn[2])])
        comp_max_xyz.append([float(mx[0]), float(mx[1]), float(mx[2])])
        comp_tri_start.append(tri_cursor)
        comp_tri_count.append(int(len(faces)))

        v0_chunks.append(v0)
        e1_chunks.append(e1)
        e2_chunks.append(e2)
        tri_cursor += int(len(faces))

        meta_components.append(
            {
                "component_id": name,
                "building_id": base_name,
                "n_triangles": int(len(faces)),
                "min_xyz": [round(float(x), 3) for x in mn],
                "max_xyz": [round(float(x), 3) for x in mx],
            }
        )

    tri_v0 = np.vstack(v0_chunks).astype(np.float32) if v0_chunks else np.zeros((0, 3), dtype=np.float32)
    tri_e1 = np.vstack(e1_chunks).astype(np.float32) if e1_chunks else np.zeros((0, 3), dtype=np.float32)
    tri_e2 = np.vstack(e2_chunks).astype(np.float32) if e2_chunks else np.zeros((0, 3), dtype=np.float32)

    digest = hashlib.sha256(tri_v0.tobytes() + tri_e1.tobytes() + tri_e2.tobytes()).hexdigest()[:12]
    geom_ver = f"munich-mesh-{len(comp_ids)}m-{tri_cursor}t-{digest}"

    npz_path = target_dir / "munich_mesh_geometry.npz"
    np.savez_compressed(
        npz_path,
        comp_ids=np.array(comp_ids),
        building_ids=np.array(building_ids),
        comp_min_xyz=np.asarray(comp_min_xyz, dtype=np.float32),
        comp_max_xyz=np.asarray(comp_max_xyz, dtype=np.float32),
        comp_tri_start=np.asarray(comp_tri_start, dtype=np.int32),
        comp_tri_count=np.asarray(comp_tri_count, dtype=np.int32),
        tri_v0=tri_v0,
        tri_e1=tri_e1,
        tri_e2=tri_e2,
        geometry_version=np.array(geom_ver),
    )

    manifest = {
        "geometry_version": geom_ver,
        "source": "rt.scene.munich (merge_shapes=False)",
        "component_count": len(comp_ids),
        "triangle_count": tri_cursor,
        "npz_file": str(npz_path),
        "npz_size_bytes": int(npz_path.stat().st_size),
        "components_sample": meta_components[:25],
    }
    manifest_path = target_dir / "munich_mesh_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    print(json.dumps(extract_munich_refined_geometry(), indent=2))
