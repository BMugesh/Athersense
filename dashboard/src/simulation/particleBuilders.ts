import * as THREE from "three";
import type { BuildingObstacle, ParticleTier } from "./types";

export const PARTICLE_TIER_BUDGETS: Record<
  ParticleTier,
  { urban: number; drone: number; shell: number; field: number }
> = {
  full: { urban: 52000, drone: 2400, shell: 650, field: 6500 },
  balanced: { urban: 18000, drone: 1200, shell: 360, field: 2400 },
  reduced: { urban: 4500, drone: 550, shell: 160, field: 650 },
};

/**
 * Deterministic hash in [0, 1) so particle point clouds never flicker across renders.
 */
function seeded01(idx: number): number {
  const x = Math.sin(idx * 12.9898 + 78.233) * 43758.5453;
  return x - Math.floor(x);
}

/**
 * Samples Munich 3D urban buildings (all 125 footprints or demo blocks) into a single
 * static GPU BufferGeometry point cloud with soft edge-highlighted roof & facade points.
 */
export function buildUrbanParticleCloud(
  buildings: BuildingObstacle[],
  budget: number
): THREE.BufferGeometry {
  const geo = new THREE.BufferGeometry();
  if (buildings.length === 0 || budget <= 0) {
    geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(0), 3));
    geo.setAttribute("aColor", new THREE.BufferAttribute(new Float32Array(0), 3));
    geo.setAttribute("aScale", new THREE.BufferAttribute(new Float32Array(0), 1));
    geo.setAttribute("aPhase", new THREE.BufferAttribute(new Float32Array(0), 1));
    return geo;
  }

  // Distribute particle budget proportionally to each building's surface area (perimeter * height)
  // while guaranteeing at least 32 particles per building so all 125 Munich footprints appear.
  const weights: number[] = [];
  let weightSum = 0;
  for (let bi = 0; bi < buildings.length; bi++) {
    const b = buildings[bi];
    const poly =
      b.footprint && b.footprint.length >= 3
        ? b.footprint
        : [
            [b.center[0] - b.size[0] / 2, b.center[2] - b.size[2] / 2],
            [b.center[0] + b.size[0] / 2, b.center[2] - b.size[2] / 2],
            [b.center[0] + b.size[0] / 2, b.center[2] + b.size[2] / 2],
            [b.center[0] - b.size[0] / 2, b.center[2] + b.size[2] / 2],
          ];
    let perim = 0;
    for (let e = 0; e < poly.length; e++) {
      const a = poly[e];
      const c = poly[(e + 1) % poly.length];
      perim += Math.hypot(c[0] - a[0], c[1] - a[1]);
    }
    const w = Math.max(1.0, perim * Math.max(2.0, b.height));
    weights.push(w);
    weightSum += w;
  }

  const minPerBldg = Math.min(32, Math.max(8, Math.floor(budget / Math.max(1, buildings.length))));
  const remBudget = Math.max(0, budget - minPerBldg * buildings.length);
  const counts = weights.map((w) => minPerBldg + Math.round((w / Math.max(1, weightSum)) * remBudget));
  const total = counts.reduce((a, c) => a + c, 0);
  const positions = new Float32Array(total * 3);
  const colors = new Float32Array(total * 3);
  const scales = new Float32Array(total);
  const phases = new Float32Array(total);

  let writeIdx = 0;
  for (let bi = 0; bi < buildings.length; bi++) {
    const b = buildings[bi];
    const perBuilding = counts[bi];
    const poly =
      b.footprint && b.footprint.length >= 3
        ? b.footprint
        : [
            [b.center[0] - b.size[0] / 2, b.center[2] - b.size[2] / 2],
            [b.center[0] + b.size[0] / 2, b.center[2] - b.size[2] / 2],
            [b.center[0] + b.size[0] / 2, b.center[2] + b.size[2] / 2],
            [b.center[0] - b.size[0] / 2, b.center[2] + b.size[2] / 2],
          ];
    const h = Math.max(2.0, b.height);
    const nEdges = poly.length;

    for (let pi = 0; pi < perBuilding; pi++) {
      const gid = writeIdx;
      const r1 = seeded01(gid * 3 + 1);
      const r2 = seeded01(gid * 3 + 2);
      const r3 = seeded01(gid * 3 + 3);

      const eIdx = Math.floor(r1 * nEdges) % nEdges;
      const pA = poly[eIdx];
      const pB = poly[(eIdx + 1) % nEdges];
      const px = pA[0] + (pB[0] - pA[0]) * r2;
      const pz = pA[1] + (pB[1] - pA[1]) * r2;

      // Concentrate points along roof ridge (42%), vertical corners (28%), and facade lattice (30%)
      let py: number;
      let isRoof = false;
      if (r3 < 0.42) {
        py = h * (0.94 + 0.06 * r3);
        isRoof = true;
      } else if (r3 < 0.70) {
        const corner = poly[eIdx];
        positions[gid * 3] = corner[0] + (r2 - 0.5) * 0.15;
        positions[gid * 3 + 1] = (r3 - 0.42) / 0.28 * h;
        positions[gid * 3 + 2] = corner[1] + (r1 - 0.5) * 0.15;
        py = positions[gid * 3 + 1];
      } else {
        py = ((r3 - 0.70) / 0.30) * h;
      }

      if (r3 < 0.42 || r3 >= 0.70) {
        positions[gid * 3] = px;
        positions[gid * 3 + 1] = py;
        positions[gid * 3 + 2] = pz;
      }

      // Deep moss-slate wall dots brightening to muted cyan on roof ridges
      const roofTint = isRoof ? 1.0 : 0.38 + 0.48 * (py / h);
      colors[gid * 3] = 0.20 + 0.24 * roofTint;
      colors[gid * 3 + 1] = 0.38 + 0.50 * roofTint;
      colors[gid * 3 + 2] = 0.48 + 0.48 * roofTint;
      scales[gid] = isRoof ? 2.25 : 1.55;
      phases[gid] = r1 * Math.PI * 2;
      writeIdx++;
    }
  }

  geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geo.setAttribute("aColor", new THREE.BufferAttribute(colors, 3));
  geo.setAttribute("aScale", new THREE.BufferAttribute(scales, 1));
  geo.setAttribute("aPhase", new THREE.BufferAttribute(phases, 1));
  return geo;
}

/**
 * Generates a luminous quadrotor UAV particle silhouette (~550 - 2,400 dots)
 * in local drone space (+Z forward, +Y up).
 */
export function buildDroneParticleCloud(numPoints: number): THREE.BufferGeometry {
  const n = Math.max(120, numPoints);
  const positions = new Float32Array(n * 3);
  const colors = new Float32Array(n * 3);
  const scales = new Float32Array(n);
  const phases = new Float32Array(n);

  const armVecs: Array<[number, number]> = [
    [1.05, 1.05],
    [-1.05, 1.05],
    [1.05, -1.05],
    [-1.05, -1.05],
  ];

  for (let i = 0; i < n; i++) {
    const r1 = seeded01(i * 5 + 11);
    const r2 = seeded01(i * 5 + 12);
    const r3 = seeded01(i * 5 + 13);
    const r4 = seeded01(i * 5 + 14);

    let x = 0;
    let y = 0;
    let z = 0;
    let col: [number, number, number] = [0.85, 0.92, 0.95];
    let scale = 1.8;

    if (r1 < 0.32) {
      // Ellipsoidal airframe core
      const th = r2 * Math.PI * 2;
      const ph = Math.acos(2 * r3 - 1);
      const rad = 0.45 + 0.45 * Math.pow(r4, 0.4);
      x = Math.sin(ph) * Math.cos(th) * rad * 0.95;
      y = Math.cos(ph) * rad * 0.42;
      z = Math.sin(ph) * Math.sin(th) * rad * 1.35;
      col = [0.82, 0.91, 0.94];
      scale = 2.0;
    } else if (r1 < 0.52) {
      // Four structural booms
      const arm = armVecs[Math.floor(r2 * 4) % 4];
      const u = r3;
      x = arm[0] * u + (r4 - 0.5) * 0.1;
      y = 0.08 * u + (r4 - 0.5) * 0.06;
      z = arm[1] * u + (r4 - 0.5) * 0.1;
      col = [0.46, 0.85, 0.92];
      scale = 1.6;
    } else {
      // Four shimmering rotor discs
      const arm = armVecs[Math.floor(r2 * 4) % 4];
      const ang = r3 * Math.PI * 2;
      const rad = 0.15 + 0.52 * Math.sqrt(r4);
      x = arm[0] + Math.cos(ang) * rad;
      y = 0.25 + (r4 - 0.5) * 0.04;
      z = arm[1] + Math.sin(ang) * rad;
      col = [0.33, 0.85, 0.91]; // Soft cyan rotor aura
      scale = 1.55;
    }

    positions[i * 3] = x;
    positions[i * 3 + 1] = y;
    positions[i * 3 + 2] = z;
    colors[i * 3] = col[0];
    colors[i * 3 + 1] = col[1];
    colors[i * 3 + 2] = col[2];
    scales[i] = scale;
    phases[i] = r3 * Math.PI * 2;
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geo.setAttribute("aColor", new THREE.BufferAttribute(colors, 3));
  geo.setAttribute("aScale", new THREE.BufferAttribute(scales, 1));
  geo.setAttribute("aPhase", new THREE.BufferAttribute(phases, 1));
  return geo;
}

/**
 * Generates unit-sphere Fibonacci lattice points scaled dynamically by uncertainty radius.
 */
export function buildUncertaintyShellCloud(numPoints: number): THREE.BufferGeometry {
  const n = Math.max(64, numPoints);
  const positions = new Float32Array(n * 3);
  const colors = new Float32Array(n * 3);
  const scales = new Float32Array(n);
  const phases = new Float32Array(n);
  const goldenAngle = Math.PI * (3 - Math.sqrt(5));

  for (let i = 0; i < n; i++) {
    const y = 1 - (i / Math.max(n - 1, 1)) * 2;
    const r = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = goldenAngle * i;
    positions[i * 3] = Math.cos(theta) * r;
    positions[i * 3 + 1] = y;
    positions[i * 3 + 2] = Math.sin(theta) * r;
    colors[i * 3] = 0.44;
    colors[i * 3 + 1] = 0.90;
    colors[i * 3 + 2] = 0.68;
    scales[i] = 1.45;
    phases[i] = (i / n) * Math.PI * 2;
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geo.setAttribute("aColor", new THREE.BufferAttribute(colors, 3));
  geo.setAttribute("aScale", new THREE.BufferAttribute(scales, 1));
  geo.setAttribute("aPhase", new THREE.BufferAttribute(phases, 1));
  return geo;
}
