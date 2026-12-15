import type {
  BuildingObstacle,
  SensorObservation,
  SignalPath,
  SimulationConfig,
  SimulationState,
  Vec3,
} from "./types";

const C_LIGHT = 299_792_458; // m/s

// Stylized urban blocks arranged to showcase direct LoS, specular wall reflections,
// and clear shadowing episodes as the drone loops through the corridor.
export const DEMO_BUILDINGS: BuildingObstacle[] = [
  {
    id: "bldg_center_shadow",
    label: "Block A (Central Tower)",
    center: [-2, 10, 2],
    size: [14, 20, 11],
    height: 20,
    footprint: [
      [-9, -3.5],
      [5, -3.5],
      [5, 7.5],
      [-9, 7.5],
    ],
  },
  {
    id: "bldg_north_reflector",
    label: "Block B (North Facade)",
    center: [4, 9, -24],
    size: [24, 18, 10],
    height: 18,
    footprint: [
      [-8, -29],
      [16, -29],
      [16, -19],
      [-8, -19],
    ],
  },
  {
    id: "bldg_south_reflector",
    label: "Block C (South Hall)",
    center: [6, 8, 25],
    size: [20, 16, 9],
    height: 16,
    footprint: [
      [-4, 20.5],
      [16, 20.5],
      [16, 29.5],
      [-4, 29.5],
    ],
  },
  {
    id: "bldg_east_tower",
    label: "Block D (East Annex)",
    center: [24, 11, -10],
    size: [10, 22, 14],
    height: 22,
    footprint: [
      [19, -17],
      [29, -17],
      [29, -3],
      [19, -3],
    ],
  },
];

export const TX_POSITION: Vec3 = [-34, 15, -14];
export const RX1_POSITION: Vec3 = [34, 13, 14];
export const RX2_POSITION: Vec3 = [-16, 14, 28];

function dist3(a: Vec3, b: Vec3): number {
  const dx = a[0] - b[0];
  const dy = a[1] - b[1];
  const dz = a[2] - b[2];
  return Math.sqrt(dx * dx + dy * dy + dz * dz);
}

function lerp3(a: Vec3, b: Vec3, t: number): Vec3 {
  return [
    a[0] + (b[0] - a[0]) * t,
    a[1] + (b[1] - a[1]) * t,
    a[2] + (b[2] - a[2]) * t,
  ];
}

// Deterministic pseudo-random helper for repeatable demonstration uncertainty
function deterministicNoise(timeS: number, seed: number): number {
  return (
    Math.sin(timeS * 2.3 + seed * 1.7) * 0.55 +
    Math.cos(timeS * 4.1 + seed * 3.1) * 0.45
  );
}

/**
 * Ray-segment vs Axis-Aligned Bounding Box intersection (slab method).
 * Returns smallest t in (0.01, 0.99) if segment hits the building, else null.
 */
function intersectSegmentAABB(
  p0: Vec3,
  p1: Vec3,
  b: BuildingObstacle
): { t: number; point: Vec3 } | null {
  const minX = b.center[0] - b.size[0] / 2;
  const maxX = b.center[0] + b.size[0] / 2;
  const minY = 0;
  const maxY = b.height;
  const minZ = b.center[2] - b.size[2] / 2;
  const maxZ = b.center[2] + b.size[2] / 2;

  const dir: Vec3 = [p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]];
  let tmin = 0.005;
  let tmax = 0.995;

  const bounds: Array<[number, number, number, number]> = [
    [p0[0], dir[0], minX, maxX],
    [p0[1], dir[1], minY, maxY],
    [p0[2], dir[2], minZ, maxZ],
  ];

  for (const [origin, d, bMin, bMax] of bounds) {
    if (Math.abs(d) < 1e-7) {
      if (origin < bMin || origin > bMax) return null;
    } else {
      let t1 = (bMin - origin) / d;
      let t2 = (bMax - origin) / d;
      if (t1 > t2) [t1, t2] = [t2, t1];
      tmin = Math.max(tmin, t1);
      tmax = Math.min(tmax, t2);
      if (tmin > tmax) return null;
    }
  }

  return {
    t: tmin,
    point: lerp3(p0, p1, tmin),
  };
}

function findFirstObstruction(
  p0: Vec3,
  p1: Vec3,
  buildings: BuildingObstacle[]
): { t: number; point: Vec3; buildingId: string } | null {
  let best: { t: number; point: Vec3; buildingId: string } | null = null;
  for (const b of buildings) {
    const hit = intersectSegmentAABB(p0, p1, b);
    if (hit && (!best || hit.t < best.t)) {
      best = { ...hit, buildingId: b.id };
    }
  }
  return best;
}

/**
 * Computes exact specular reflection point off a horizontal facade plane z = planeZ
 * within [minX, maxX] and height [0, maxY] using the image-source method.
 */
function computeZPlaneReflection(
  tx: Vec3,
  rx: Vec3,
  planeZ: number,
  minX: number,
  maxX: number,
  maxY: number,
  buildings: BuildingObstacle[],
  ignoreBuildingId: string
): Vec3 | null {
  // Both points must lie on the same side of the reflective facade
  if ((tx[2] - planeZ) * (rx[2] - planeZ) <= 0) return null;

  const rxImg: Vec3 = [rx[0], rx[1], 2 * planeZ - rx[2]];
  const denom = rxImg[2] - tx[2];
  if (Math.abs(denom) < 1e-5) return null;

  const u = (planeZ - tx[2]) / denom;
  if (u <= 0.05 || u >= 0.95) return null;

  const bounce: Vec3 = [
    tx[0] + (rxImg[0] - tx[0]) * u,
    tx[1] + (rxImg[1] - tx[1]) * u,
    planeZ,
  ];

  if (bounce[0] < minX + 0.5 || bounce[0] > maxX - 0.5) return null;
  if (bounce[1] < 1.0 || bounce[1] > maxY - 0.5) return null;

  const otherBuildings = buildings.filter((b) => b.id !== ignoreBuildingId);
  // Nudge bounce point 0.25m away from wall along normal for occlusion test
  const side = tx[2] > planeZ ? 0.25 : -0.25;
  const bounceSafe: Vec3 = [bounce[0], bounce[1], bounce[2] + side];

  if (findFirstObstruction(tx, bounceSafe, otherBuildings)) return null;
  if (findFirstObstruction(bounceSafe, rx, otherBuildings)) return null;

  return bounce;
}

/**
 * Smooth closed 3D UAV trajectory weaving cleanly between unobstructed LoS zones
 * and the central Block A shadow corridor.
 */
export function evaluateDroneKinematics(simTimeS: number): {
  position: Vec3;
  velocity: Vec3;
  headingRad: number;
} {
  const omega = 0.24; // ~26s full loop
  const theta = simTimeS * omega;

  const posAt = (t: number): Vec3 => {
    const a = t * omega;
    // Lissajous-inspired corridor path passing in front of and behind Block A
    const x = 25 * Math.sin(a) + 4 * Math.sin(2 * a);
    const z = 18 * Math.cos(a) - 3 * Math.sin(2 * a);
    const y = 7.5 + 3.2 * Math.sin(a * 1.5 + 0.6);
    return [x, y, z];
  };

  const dt = 0.05;
  const p = posAt(simTimeS);
  const pNext = posAt(simTimeS + dt);
  const vel: Vec3 = [
    (pNext[0] - p[0]) / dt,
    (pNext[1] - p[1]) / dt,
    (pNext[2] - p[2]) / dt,
  ];
  const headingRad = Math.atan2(vel[2], vel[0]);
  void theta;
  return { position: p, velocity: vel, headingRad };
}

export function stepDemoSimulation(
  simTimeS: number,
  config: SimulationConfig,
  prevTrail: Vec3[],
  prevFusedTrail: Vec3[],
  stepCount: number
): SimulationState {
  const buildings = config.showObstacles ? DEMO_BUILDINGS : [];
  const { position: dronePos, velocity: droneVel, headingRad } =
    evaluateDroneKinematics(simTimeS);

  // Predicted trajectory (short forward horizon over next 3.0s)
  const predictedTrajectory: Vec3[] = [];
  for (let i = 1; i <= 10; i++) {
    const future = evaluateDroneKinematics(simTimeS + i * 0.3);
    predictedTrajectory.push(future.position);
  }

  const trail =
    stepCount % 3 === 0 || prevTrail.length === 0
      ? [...prevTrail.slice(-55), dronePos]
      : prevTrail;

  const receivers = [
    { id: "rx_primary", label: "RECEIVER", position: RX1_POSITION, active: true },
    {
      id: "rx_secondary",
      label: "SENSOR 2",
      position: RX2_POSITION,
      active: config.enableSecondReceiver,
    },
  ];

  const signalPaths: SignalPath[] = [];

  // 1. TX -> RX1 Direct or Obstructed Path
  const txRx1Hit = findFirstObstruction(TX_POSITION, RX1_POSITION, buildings);
  const directDist = dist3(TX_POSITION, RX1_POSITION);
  if (txRx1Hit) {
    signalPaths.push({
      id: "path_tx_rx1_obstructed",
      kind: "obstructed",
      fromId: "tx_primary",
      toId: "rx_primary",
      points: [TX_POSITION, RX1_POSITION],
      obstructionPoint: txRx1Hit.point,
      obstructionBuildingId: txRx1Hit.buildingId,
      strengthDbm: -86.4,
      attenuationFactor: 0.22,
      delayNs: (directDist / C_LIGHT) * 1e9,
      label: "Obstructed Direct Path",
    });
  } else {
    signalPaths.push({
      id: "path_tx_rx1_direct",
      kind: "direct",
      fromId: "tx_primary",
      toId: "rx_primary",
      points: [TX_POSITION, RX1_POSITION],
      strengthDbm: -61.5,
      attenuationFactor: 1.0,
      delayNs: (directDist / C_LIGHT) * 1e9,
      label: "Direct Signal (LOS)",
    });
  }

  // 2. Specular Reflections TX -> Wall -> RX1 (North & South reflectors)
  const northBldg = buildings.find((b) => b.id === "bldg_north_reflector");
  if (northBldg) {
    const bounceN = computeZPlaneReflection(
      TX_POSITION,
      RX1_POSITION,
      northBldg.center[2] + northBldg.size[2] / 2, // south-facing facade z = -19
      northBldg.center[0] - northBldg.size[0] / 2,
      northBldg.center[0] + northBldg.size[0] / 2,
      northBldg.height,
      buildings,
      northBldg.id
    );
    if (bounceN) {
      const len = dist3(TX_POSITION, bounceN) + dist3(bounceN, RX1_POSITION);
      signalPaths.push({
        id: "path_tx_north_rx1",
        kind: "reflected",
        fromId: "tx_primary",
        toId: "rx_primary",
        points: [TX_POSITION, bounceN, RX1_POSITION],
        bouncePoint: bounceN,
        strengthDbm: -68.8,
        attenuationFactor: 0.72,
        delayNs: (len / C_LIGHT) * 1e9,
        label: "Reflected Path (North Facade)",
      });
    }
  }

  const southBldg = buildings.find((b) => b.id === "bldg_south_reflector");
  if (southBldg) {
    const bounceS = computeZPlaneReflection(
      TX_POSITION,
      RX1_POSITION,
      southBldg.center[2] - southBldg.size[2] / 2, // north-facing facade z = +20.5
      southBldg.center[0] - southBldg.size[0] / 2,
      southBldg.center[0] + southBldg.size[0] / 2,
      southBldg.height,
      buildings,
      southBldg.id
    );
    if (bounceS) {
      const len = dist3(TX_POSITION, bounceS) + dist3(bounceS, RX1_POSITION);
      signalPaths.push({
        id: "path_tx_south_rx1",
        kind: "reflected",
        fromId: "tx_primary",
        toId: "rx_primary",
        points: [TX_POSITION, bounceS, RX1_POSITION],
        bouncePoint: bounceS,
        strengthDbm: -70.4,
        attenuationFactor: 0.68,
        delayNs: (len / C_LIGHT) * 1e9,
        label: "Reflected Path (South Facade)",
      });
    }
  }

  // 3. Target Echo / Bistatic Paths: TX -> Drone -> Active Receivers
  const txToDroneHit = findFirstObstruction(TX_POSITION, dronePos, buildings);
  const droneToRx1Hit = findFirstObstruction(dronePos, RX1_POSITION, buildings);

  const rx1LegBlocked = Boolean(txToDroneHit || droneToRx1Hit);
  const txDroneRx1Dist = dist3(TX_POSITION, dronePos) + dist3(dronePos, RX1_POSITION);

  if (rx1LegBlocked) {
    const hitPoint = txToDroneHit?.point ?? droneToRx1Hit?.point;
    signalPaths.push({
      id: "path_drone_rx1_blocked",
      kind: "obstructed",
      fromId: "tx_primary",
      toId: "rx_primary",
      points: [TX_POSITION, dronePos, RX1_POSITION],
      obstructionPoint: hitPoint,
      obstructionBuildingId:
        txToDroneHit?.buildingId ?? droneToRx1Hit?.buildingId,
      strengthDbm: -88.2,
      attenuationFactor: 0.25,
      delayNs: (txDroneRx1Dist / C_LIGHT) * 1e9,
      label: "Obstructed Target Echo (RX1)",
    });
  } else {
    signalPaths.push({
      id: "path_drone_rx1_echo",
      kind: "reflected",
      fromId: "tx_primary",
      toId: "rx_primary",
      points: [TX_POSITION, dronePos, RX1_POSITION],
      bouncePoint: dronePos,
      strengthDbm: -66.2,
      attenuationFactor: 0.85,
      delayNs: (txDroneRx1Dist / C_LIGHT) * 1e9,
      label: "Dynamic Target Echo (TX → Object → RX1)",
    });
  }

  // Secondary Receiver Paths when Multi-Sensor Fusion is active
  const droneToRx2Hit = findFirstObstruction(dronePos, RX2_POSITION, buildings);
  const txToRx2Hit = findFirstObstruction(TX_POSITION, RX2_POSITION, buildings);
  if (config.enableSecondReceiver) {
    const txRx2Dist = dist3(TX_POSITION, RX2_POSITION);
    signalPaths.push({
      id: "path_tx_rx2_direct",
      kind: txToRx2Hit ? "obstructed" : "direct",
      fromId: "tx_primary",
      toId: "rx_secondary",
      points: [TX_POSITION, RX2_POSITION],
      obstructionPoint: txToRx2Hit?.point,
      strengthDbm: txToRx2Hit ? -82.0 : -63.4,
      attenuationFactor: txToRx2Hit ? 0.3 : 0.92,
      delayNs: (txRx2Dist / C_LIGHT) * 1e9,
      label: txToRx2Hit ? "Obstructed Path (Sensor 2)" : "Direct Signal (Sensor 2)",
    });

    const rx2Blocked = Boolean(txToDroneHit || droneToRx2Hit);
    const txDroneRx2Dist = dist3(TX_POSITION, dronePos) + dist3(dronePos, RX2_POSITION);
    signalPaths.push({
      id: "path_drone_rx2_echo",
      kind: rx2Blocked ? "obstructed" : "reflected",
      fromId: "tx_primary",
      toId: "rx_secondary",
      points: [TX_POSITION, dronePos, RX2_POSITION],
      bouncePoint: rx2Blocked ? undefined : dronePos,
      obstructionPoint: txToDroneHit?.point ?? droneToRx2Hit?.point,
      strengthDbm: rx2Blocked ? -84.5 : -65.1,
      attenuationFactor: rx2Blocked ? 0.32 : 0.88,
      delayNs: (txDroneRx2Dist / C_LIGHT) * 1e9,
      label: rx2Blocked
        ? "Shadowed Target Echo (Sensor 2)"
        : "Target Echo (TX → Object → Sensor 2)",
    });
  }

  // 4. Individual Sensor Observations & Multi-Sensor Fusion
  const rx1ErrorScale = rx1LegBlocked ? 4.4 : 1.35;
  const rx1ObsPos: Vec3 = [
    dronePos[0] + deterministicNoise(simTimeS, 1.1) * rx1ErrorScale,
    Math.max(1.5, dronePos[1] + deterministicNoise(simTimeS, 2.2) * (rx1ErrorScale * 0.45)),
    dronePos[2] + deterministicNoise(simTimeS, 3.3) * rx1ErrorScale,
  ];
  const rx1Snr = rx1LegBlocked ? 6.2 + Math.sin(simTimeS) * 1.4 : 21.4 + Math.cos(simTimeS * 0.8) * 1.2;

  const observations: SensorObservation[] = [
    {
      sensorId: "rx_primary",
      sensorLabel: "RECEIVER 1",
      position: RX1_POSITION,
      estimatedTargetPos: rx1ObsPos,
      uncertaintyRadiusM: rx1LegBlocked ? 5.6 : 2.1,
      losToTarget: !rx1LegBlocked,
      snrDb: rx1Snr,
      status: rx1LegBlocked ? "SHADOWED" : "LOCKED",
    },
  ];

  let fusedPos: Vec3 = rx1ObsPos;
  let fusedRadius = observations[0].uncertaintyRadiusM;
  let confidence = rx1LegBlocked ? 0.48 : 0.81;

  if (config.enableSecondReceiver) {
    const rx2LegBlocked = Boolean(txToDroneHit || droneToRx2Hit);
    const rx2ErrorScale = rx2LegBlocked ? 4.1 : 1.25;
    const rx2ObsPos: Vec3 = [
      dronePos[0] + deterministicNoise(simTimeS, 4.7) * rx2ErrorScale,
      Math.max(1.5, dronePos[1] + deterministicNoise(simTimeS, 5.9) * (rx2ErrorScale * 0.4)),
      dronePos[2] + deterministicNoise(simTimeS, 7.1) * rx2ErrorScale,
    ];
    const rx2Snr = rx2LegBlocked
      ? 7.8 + Math.cos(simTimeS) * 1.3
      : 22.8 + Math.sin(simTimeS * 0.9) * 1.1;

    observations.push({
      sensorId: "rx_secondary",
      sensorLabel: "SENSOR 2",
      position: RX2_POSITION,
      estimatedTargetPos: rx2ObsPos,
      uncertaintyRadiusM: rx2LegBlocked ? 5.1 : 1.9,
      losToTarget: !rx2LegBlocked,
      snrDb: rx2Snr,
      status: rx2LegBlocked ? "SHADOWED" : "LOCKED",
    });

    // Inverse-variance weighted fusion of both sensor perspectives
    const w1 = 1 / (observations[0].uncertaintyRadiusM ** 2);
    const w2 = 1 / (observations[1].uncertaintyRadiusM ** 2);
    const wSum = w1 + w2;
    fusedPos = [
      (rx1ObsPos[0] * w1 + rx2ObsPos[0] * w2) / wSum,
      (rx1ObsPos[1] * w1 + rx2ObsPos[1] * w2) / wSum,
      (rx1ObsPos[2] * w1 + rx2ObsPos[2] * w2) / wSum,
    ];
    fusedRadius = Math.sqrt(1 / wSum) * 1.15;
    if (!rx1LegBlocked && !rx2LegBlocked) {
      confidence = 0.94;
    } else if (!rx1LegBlocked || !rx2LegBlocked) {
      confidence = 0.84;
    } else {
      confidence = 0.62;
    }
  }

  const fusedTrail =
    stepCount % 3 === 0 || prevFusedTrail.length === 0
      ? [...prevFusedTrail.slice(-55), fusedPos]
      : prevFusedTrail;

  const directCount = signalPaths.filter((p) => p.kind === "direct").length;
  const reflectedCount = signalPaths.filter((p) => p.kind === "reflected").length;
  const obstructedCount = signalPaths.filter((p) => p.kind === "obstructed").length;

  const bestSignal = signalPaths.reduce(
    (max, p) => Math.max(max, p.strengthDbm),
    -95
  );
  const bestSnr = observations.reduce((m, o) => Math.max(m, o.snrDb), 0);
  const speedMps = Math.sqrt(
    droneVel[0] ** 2 + droneVel[1] ** 2 + droneVel[2] ** 2
  );
  const posErrorM = dist3(dronePos, fusedPos);

  const trackingStatus =
    confidence >= 0.72
      ? "OBJECT TRACKED"
      : confidence >= 0.5
        ? "UNCERTAIN ESTIMATE"
        : "REACQUIRING";

  return {
    simTimeS,
    stepCount,
    transmitter: {
      id: "tx_primary",
      label: "TRANSMITTER",
      position: TX_POSITION,
    },
    receivers,
    buildings,
    drone: {
      position: dronePos,
      velocity: droneVel,
      headingRad,
      trail,
      predictedTrajectory,
    },
    signalPaths,
    sensorObservations: observations,
    fusedEstimate: {
      position: fusedPos,
      uncertaintyRadiusM: fusedRadius,
      confidence,
      trail: fusedTrail,
    },
    telemetry: {
      sourceLabel: "SIMULATED",
      signalStrengthDbm: Number(bestSignal.toFixed(1)),
      snrDb: Number(bestSnr.toFixed(1)),
      activePathCount: signalPaths.length,
      directPathCount: directCount,
      reflectedPathCount: reflectedCount,
      obstructedPathCount: obstructedCount,
      objectPosition: dronePos,
      estimatedPosition: fusedPos,
      estimatedVelocityMps: Number(speedMps.toFixed(2)),
      velocityVec: droneVel,
      trackingConfidencePct: Math.round(confidence * 100),
      trackingStatus,
      activeSensors: config.enableSecondReceiver ? 2 : 1,
      positionErrorM: Number(posErrorM.toFixed(2)),
    },
  };
}
