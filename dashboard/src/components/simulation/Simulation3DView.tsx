import React, { useCallback, useEffect, useRef, useState } from "react";
import * as THREE from "three";
import {
  AetherCameraController,
  type AxisProjection,
  type TouchMoveInput,
} from "../../simulation/cameraController";
import {
  GRID_FRAGMENT,
  GRID_VERTEX,
  PARTICLES_FRAGMENT,
  PARTICLES_VERTEX,
  POINT_CLOUD_FRAGMENT,
  POINT_CLOUD_VERTEX,
  SIGNAL_PULSE_FRAGMENT,
  SIGNAL_PULSE_VERTEX,
  WAVEFRONT_FRAGMENT,
  WAVEFRONT_VERTEX,
} from "../../simulation/shaders";
import {
  PARTICLE_TIER_BUDGETS,
  buildDroneParticleCloud,
  buildUncertaintyShellCloud,
  buildUrbanParticleCloud,
} from "../../simulation/particleBuilders";
import type {
  ConceptId,
  ParticleTier,
  SavedCameraPose,
  SimulationConfig,
  SimulationState,
  Vec3,
} from "../../simulation/types";
import { munichToScene } from "../../api/backendAdapter";
import { OrientationGizmo } from "./OrientationGizmo";

interface Simulation3DViewProps {
  simState: SimulationState;
  config: SimulationConfig;
  focusedMode: boolean;
  reducedMotion: boolean;
  savedPoseRef: React.MutableRefObject<SavedCameraPose | null>;
  onSelectConcept: (concept: ConceptId) => void;
  onResetCamera: () => void;
  onWebGLError: () => void;
}

interface ProjectedLabel {
  id: string;
  text: string;
  subtext?: string;
  x: number;
  y: number;
  visible: boolean;
  accent: string;
  concept?: ConceptId;
  worldPos: Vec3;
}

const MAX_SIGNAL_PATHS = 8;
const MAX_EXTRA_TRACKS = 7;

function createSignalLineMesh(
  colorHex: number,
  opacity: number,
  pulseSpeed: number
): THREE.Line {
  const geo = new THREE.BufferGeometry();
  const maxVerts = 64;
  const positions = new Float32Array(maxVerts * 3);
  const progress = new Float32Array(maxVerts);
  geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geo.setAttribute("aProgress", new THREE.BufferAttribute(progress, 1));
  geo.setDrawRange(0, 0);

  const mat = new THREE.ShaderMaterial({
    vertexShader: SIGNAL_PULSE_VERTEX,
    fragmentShader: SIGNAL_PULSE_FRAGMENT,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 },
      uColor: { value: new THREE.Color(colorHex) },
      uBaseOpacity: { value: opacity },
      uPulseSpeed: { value: pulseSpeed },
      uObstructionT: { value: 2.0 },
      uHighlight: { value: 0.0 },
      uReducedMotion: { value: 0.0 },
    },
  });

  const line = new THREE.Line(geo, mat);
  line.frustumCulled = false;
  return line;
}

function updateSegmentedLine(
  line: THREE.Line,
  points: Vec3[],
  subdivisions = 40
): void {
  if (points.length < 2) {
    line.visible = false;
    return;
  }
  line.visible = true;
  const posAttr = line.geometry.getAttribute("position") as THREE.BufferAttribute;
  const progAttr = line.geometry.getAttribute("aProgress") as THREE.BufferAttribute;

  const segLengths: number[] = [];
  let totalLen = 0;
  for (let i = 0; i < points.length - 1; i++) {
    const dx = points[i + 1][0] - points[i][0];
    const dy = points[i + 1][1] - points[i][1];
    const dz = points[i + 1][2] - points[i][2];
    const len = Math.sqrt(dx * dx + dy * dy + dz * dz);
    segLengths.push(len);
    totalLen += len;
  }
  if (totalLen < 1e-4) {
    line.visible = false;
    return;
  }

  let vertIdx = 0;
  for (let i = 0; i <= subdivisions; i++) {
    const u = i / subdivisions;
    const targetDist = u * totalLen;
    let acc = 0;
    let segIdx = 0;
    while (segIdx < segLengths.length - 1 && acc + segLengths[segIdx] < targetDist) {
      acc += segLengths[segIdx];
      segIdx++;
    }
    const localU =
      segLengths[segIdx] > 1e-5 ? (targetDist - acc) / segLengths[segIdx] : 0;
    const a = points[segIdx];
    const b = points[segIdx + 1];
    posAttr.setXYZ(
      vertIdx,
      a[0] + (b[0] - a[0]) * localU,
      a[1] + (b[1] - a[1]) * localU,
      a[2] + (b[2] - a[2]) * localU
    );
    progAttr.setX(vertIdx, u);
    vertIdx++;
  }

  posAttr.needsUpdate = true;
  progAttr.needsUpdate = true;
  line.geometry.setDrawRange(0, vertIdx);
}

export const Simulation3DView: React.FC<Simulation3DViewProps> = ({
  simState,
  config,
  focusedMode,
  reducedMotion,
  savedPoseRef,
  onSelectConcept,
  onResetCamera,
  onWebGLError,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cameraCtrlRef = useRef<AetherCameraController | null>(null);
  const stateRef = useRef(simState);
  const configRef = useRef(config);
  const focusedRef = useRef(focusedMode);
  const reducedMotionRef = useRef(reducedMotion);
  const onSelectRef = useRef(onSelectConcept);
  const onWebGLErrorRef = useRef(onWebGLError);

  const [labels, setLabels] = useState<ProjectedLabel[]>([]);
  const [axes, setAxes] = useState<AxisProjection[]>([
    { label: "X", x: 1, y: 0, z: 0, color: "#E57D78" },
    { label: "Y", x: 0, y: -1, z: 0, color: "#71E6AE" },
    { label: "Z", x: 0, y: 0, z: 1, color: "#55D9E8" },
  ]);
  const [pointerLocked, setPointerLocked] = useState(false);

  stateRef.current = simState;
  configRef.current = config;
  focusedRef.current = focusedMode;
  reducedMotionRef.current = reducedMotion;
  onSelectRef.current = onSelectConcept;
  onWebGLErrorRef.current = onWebGLError;

  // Apply camera setting/mode changes cleanly without re-mounting WebGL
  useEffect(() => {
    cameraCtrlRef.current?.applySettings(
      config.camera,
      stateRef.current,
      focusedMode
    );
  }, [
    config.camera.mode,
    config.camera.moveSensitivity,
    config.camera.zoomSpeed,
    config.camera.resetNonce,
    focusedMode,
  ]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: "high-performance",
        preserveDrawingBuffer: true,
      });
    } catch {
      onWebGLErrorRef.current();
      return;
    }

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    renderer.setPixelRatio(dpr);
    renderer.setSize(container.clientWidth, container.clientHeight);
    renderer.setClearColor(0x050608, 1);
    container.appendChild(renderer.domElement);

    const handleContextLost = (e: Event) => {
      e.preventDefault();
      onWebGLErrorRef.current();
    };
    renderer.domElement.addEventListener("webglcontextlost", handleContextLost, false);

    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(0x050608, 0.0046);

    const camera = new THREE.PerspectiveCamera(
      46,
      Math.max(1, container.clientWidth) / Math.max(1, container.clientHeight),
      0.25,
      420
    );

    const camCtrl = new AetherCameraController(
      camera,
      renderer.domElement,
      configRef.current.camera,
      stateRef.current,
      focusedRef.current,
      savedPoseRef.current,
      setPointerLocked
    );
    cameraCtrlRef.current = camCtrl;

    // Subtle scientific lighting
    const ambientLight = new THREE.AmbientLight(0x88a2b3, 0.58);
    scene.add(ambientLight);
    const dirLight = new THREE.DirectionalLight(0xcce4f0, 0.85);
    dirLight.position.set(45, 75, 35);
    scene.add(dirLight);
    const rimLight = new THREE.DirectionalLight(0x55d9e8, 0.28);
    rimLight.position.set(-50, 25, -40);
    scene.add(rimLight);

    // Ground plane + shader coordinate grid
    const groundGeo = new THREE.PlaneGeometry(200, 200);
    const groundMat = new THREE.MeshBasicMaterial({
      color: 0x080b0d,
      transparent: true,
      opacity: 0.92,
    });
    const groundMesh = new THREE.Mesh(groundGeo, groundMat);
    groundMesh.rotation.x = -Math.PI / 2;
    groundMesh.position.y = -0.05;
    scene.add(groundMesh);

    const gridGeo = new THREE.PlaneGeometry(180, 180);
    const gridMat = new THREE.ShaderMaterial({
      vertexShader: GRID_VERTEX,
      fragmentShader: GRID_FRAGMENT,
      transparent: true,
      depthWrite: false,
      uniforms: {
        uGridColor: { value: new THREE.Color(0x4b6a7a) },
        uMajorColor: { value: new THREE.Color(0x55d9e8) },
      },
    });
    const gridMesh = new THREE.Mesh(gridGeo, gridMat);
    gridMesh.rotation.x = -Math.PI / 2;
    gridMesh.position.y = 0.01;
    scene.add(gridMesh);

    // Atmospheric field particles (6,500 at Full tier, smoothly scaled by ParticleTier)
    const activeTier = configRef.current.particleTier ?? "full";
    const tierBudget = PARTICLE_TIER_BUDGETS[activeTier];
    const particleCount = tierBudget.field;
    const pPos = new Float32Array(particleCount * 3);
    const pScale = new Float32Array(particleCount);
    const pPhase = new Float32Array(particleCount);
    for (let i = 0; i < particleCount; i++) {
      pPos[i * 3] = (Math.random() - 0.5) * 140;
      pPos[i * 3 + 1] = 1.0 + Math.random() * 34;
      pPos[i * 3 + 2] = (Math.random() - 0.5) * 120;
      pScale[i] = 1.1 + Math.random() * 2.1;
      pPhase[i] = Math.random() * Math.PI * 2;
    }
    const particleGeo = new THREE.BufferGeometry();
    particleGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
    particleGeo.setAttribute("aScale", new THREE.BufferAttribute(pScale, 1));
    particleGeo.setAttribute("aPhase", new THREE.BufferAttribute(pPhase, 1));
    const particleMat = new THREE.ShaderMaterial({
      vertexShader: PARTICLES_VERTEX,
      fragmentShader: PARTICLES_FRAGMENT,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uPixelRatio: { value: dpr },
        uColor: { value: new THREE.Color(0x55d9e8) },
        uReducedMotion: { value: 0 },
      },
    });
    const particles = new THREE.Points(particleGeo, particleMat);
    scene.add(particles);

    // Phase 8.4: Static Urban Particle Skyline (single GPU BufferGeometry across up to 125 Munich polygons)
    const urbanMat = new THREE.ShaderMaterial({
      vertexShader: POINT_CLOUD_VERTEX,
      fragmentShader: POINT_CLOUD_FRAGMENT,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uPixelRatio: { value: dpr },
        uAlpha: { value: 0.72 },
        uReducedMotion: { value: 0 },
        uTintOverride: { value: new THREE.Color(0x55d9e8) },
        uUseOverride: { value: 0.0 },
      },
    });
    let urbanPointsMesh: THREE.Points | null = null;

    // Buildings group
    const buildingsGroup = new THREE.Group();
    scene.add(buildingsGroup);
    let clickableObjects: Array<{ object: THREE.Object3D; concept: ConceptId }> = [];

    const buildBuildings = (buildings: SimulationState["buildings"]) => {
      clickableObjects = clickableObjects.filter((c) => c.concept !== "obstruction");
      if (urbanPointsMesh) {
        scene.remove(urbanPointsMesh);
        urbanPointsMesh.geometry.dispose();
        urbanPointsMesh = null;
      }
      while (buildingsGroup.children.length > 0) {
        const child = buildingsGroup.children.pop()!;
        child.traverse((obj) => {
          if ((obj as THREE.Mesh).geometry) (obj as THREE.Mesh).geometry.dispose();
          if ((obj as THREE.Mesh).material) {
            const mat = (obj as THREE.Mesh).material;
            if (Array.isArray(mat)) mat.forEach((m) => m.dispose());
            else mat.dispose();
          }
        });
      }

      const curTier = configRef.current.particleTier ?? "full";
      const uBudget = PARTICLE_TIER_BUDGETS[curTier].urban;
      if (buildings.length > 0) {
        const uGeo = buildUrbanParticleCloud(buildings, uBudget);
        urbanPointsMesh = new THREE.Points(uGeo, urbanMat);
        scene.add(urbanPointsMesh);
      }

      for (const b of buildings) {
        const boxGeo = new THREE.BoxGeometry(b.size[0], b.size[1], b.size[2]);
        const boxMat = new THREE.MeshStandardMaterial({
          color: 0x0b1318,
          roughness: 0.85,
          metalness: 0.12,
          transparent: true,
          opacity: 0.36,
        });
        const mesh = new THREE.Mesh(boxGeo, boxMat);
        mesh.position.set(b.center[0], b.center[1], b.center[2]);
        mesh.userData = { concept: "obstruction" as ConceptId };

        const edges = new THREE.EdgesGeometry(boxGeo);
        const edgeMat = new THREE.LineBasicMaterial({
          color: 0x38576b,
          transparent: true,
          opacity: 0.25,
        });
        const wire = new THREE.LineSegments(edges, edgeMat);
        mesh.add(wire);

        buildingsGroup.add(mesh);
        clickableObjects.push({ object: mesh, concept: "obstruction" });
      }
    };

    const createStation = (
      pos: Vec3,
      colorHex: number,
      concept: ConceptId
    ): { group: THREE.Group; core: THREE.Mesh; ring: THREE.Mesh } => {
      const group = new THREE.Group();
      group.position.set(pos[0], 0, pos[2]);

      const mastGeo = new THREE.CylinderGeometry(0.18, 0.28, pos[1], 12);
      const mastMat = new THREE.MeshStandardMaterial({
        color: 0x263844,
        metalness: 0.6,
        roughness: 0.35,
      });
      const mast = new THREE.Mesh(mastGeo, mastMat);
      mast.position.y = pos[1] / 2;
      group.add(mast);

      const coreGeo = new THREE.OctahedronGeometry(0.85, 1);
      const coreMat = new THREE.MeshBasicMaterial({ color: colorHex });
      const core = new THREE.Mesh(coreGeo, coreMat);
      core.position.y = pos[1];
      core.userData = { concept };
      group.add(core);
      clickableObjects.push({ object: core, concept });

      const baseRingGeo = new THREE.RingGeometry(1.1, 1.35, 32);
      const baseRingMat = new THREE.MeshBasicMaterial({
        color: colorHex,
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.48,
      });
      const ring = new THREE.Mesh(baseRingGeo, baseRingMat);
      ring.rotation.x = -Math.PI / 2;
      ring.position.y = 0.08;
      group.add(ring);

      scene.add(group);
      return { group, core, ring };
    };

    const txNode = createStation(stateRef.current.transmitter.position, 0x55d9e8, "direct");
    const rx1Node = createStation(stateRef.current.receivers[0].position, 0x568dff, "reflected");
    const rx2Node = createStation(stateRef.current.receivers[1].position, 0x71e6ae, "fusion");
    const rx3Node = createStation([26, 17, 10], 0x8ad879, "fusion");
    rx3Node.group.visible = false;

    // Expanding Wavefront plane around Transmitter
    const wavefrontGeo = new THREE.PlaneGeometry(54, 54);
    const wavefrontMat = new THREE.ShaderMaterial({
      vertexShader: WAVEFRONT_VERTEX,
      fragmentShader: WAVEFRONT_FRAGMENT,
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uColor: { value: new THREE.Color(0x55d9e8) },
        uOpacity: { value: 0.68 },
        uReducedMotion: { value: 0 },
      },
    });
    const wavefrontMesh = new THREE.Mesh(wavefrontGeo, wavefrontMat);
    wavefrontMesh.rotation.x = -Math.PI / 2;
    wavefrontMesh.position.set(
      stateRef.current.transmitter.position[0],
      stateRef.current.transmitter.position[1],
      stateRef.current.transmitter.position[2]
    );
    scene.add(wavefrontMesh);

    // Drone mesh + 2,400-dot Particle UAV Silhouette
    const droneGroup = new THREE.Group();
    const droneMat = new THREE.ShaderMaterial({
      vertexShader: POINT_CLOUD_VERTEX,
      fragmentShader: POINT_CLOUD_FRAGMENT,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uPixelRatio: { value: dpr },
        uAlpha: { value: 0.94 },
        uReducedMotion: { value: 0 },
        uTintOverride: { value: new THREE.Color(0x55d9e8) },
        uUseOverride: { value: 0.0 },
      },
    });
    const droneParticleMesh = new THREE.Points(buildDroneParticleCloud(tierBudget.drone), droneMat);
    droneGroup.add(droneParticleMesh);

    // Subtle structural hit-proxy core for camera raycasting
    const droneBody = new THREE.Mesh(
      new THREE.OctahedronGeometry(0.75, 0),
      new THREE.MeshBasicMaterial({
        color: 0x55d9e8,
        transparent: true,
        opacity: 0.16,
      })
    );
    droneBody.scale.set(1.1, 0.5, 1.35);
    droneBody.userData = { concept: "tracking" as ConceptId };
    droneGroup.add(droneBody);
    scene.add(droneGroup);
    clickableObjects.push({ object: droneBody, concept: "tracking" });

    // Tracking Reticle + 650-dot Volumetric Uncertainty Shell
    const reticleGroup = new THREE.Group();
    const reticleRingMat = new THREE.MeshBasicMaterial({
      color: 0x71e6ae,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.78,
    });
    const reticleRing = new THREE.Mesh(
      new THREE.RingGeometry(1.9, 2.12, 36),
      reticleRingMat
    );
    reticleRing.rotation.x = -Math.PI / 2;
    reticleGroup.add(reticleRing);

    const shellMat = new THREE.ShaderMaterial({
      vertexShader: POINT_CLOUD_VERTEX,
      fragmentShader: POINT_CLOUD_FRAGMENT,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uPixelRatio: { value: dpr },
        uAlpha: { value: 0.65 },
        uReducedMotion: { value: 0 },
        uTintOverride: { value: new THREE.Color(0x71e6ae) },
        uUseOverride: { value: 1.0 },
      },
    });
    const uncertaintySphere = new THREE.Points(buildUncertaintyShellCloud(tierBudget.shell), shellMat);
    reticleGroup.add(uncertaintySphere);
    scene.add(reticleGroup);

    // Pooled secondary fused tracks (tracks[1..MAX_EXTRA_TRACKS]) so multi-target scenes never collapse to tracks[0]
    interface ExtraTrackSlot {
      group: THREE.Group;
      droneMat: THREE.ShaderMaterial;
      dronePoints: THREE.Points;
      shellMat: THREE.ShaderMaterial;
      shellPoints: THREE.Points;
      ringMat: THREE.MeshBasicMaterial;
      ring: THREE.Mesh;
      predLine: THREE.Line;
    }
    const extraTrackPool: ExtraTrackSlot[] = [];
    for (let i = 0; i < MAX_EXTRA_TRACKS; i++) {
      const grp = new THREE.Group();
      grp.visible = false;
      const dMat = new THREE.ShaderMaterial({
        vertexShader: POINT_CLOUD_VERTEX,
        fragmentShader: POINT_CLOUD_FRAGMENT,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        uniforms: {
          uTime: { value: 0 },
          uPixelRatio: { value: dpr },
          uAlpha: { value: 0.88 },
          uReducedMotion: { value: 0 },
          uTintOverride: { value: new THREE.Color(0x55d9e8) },
          uUseOverride: { value: 1.0 },
        },
      });
      const dPts = new THREE.Points(
        buildDroneParticleCloud(Math.max(160, Math.floor(tierBudget.drone * 0.55))),
        dMat
      );
      grp.add(dPts);

      const sMat = new THREE.ShaderMaterial({
        vertexShader: POINT_CLOUD_VERTEX,
        fragmentShader: POINT_CLOUD_FRAGMENT,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        uniforms: {
          uTime: { value: 0 },
          uPixelRatio: { value: dpr },
          uAlpha: { value: 0.55 },
          uReducedMotion: { value: 0 },
          uTintOverride: { value: new THREE.Color(0x55d9e8) },
          uUseOverride: { value: 1.0 },
        },
      });
      const sPts = new THREE.Points(
        buildUncertaintyShellCloud(Math.max(96, Math.floor(tierBudget.shell * 0.65))),
        sMat
      );
      grp.add(sPts);

      const rMat = new THREE.MeshBasicMaterial({
        color: 0x55d9e8,
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.7,
      });
      const rMesh = new THREE.Mesh(new THREE.RingGeometry(1.5, 1.72, 28), rMat);
      rMesh.rotation.x = -Math.PI / 2;
      grp.add(rMesh);
      scene.add(grp);

      const pGeo = new THREE.BufferGeometry();
      pGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(16 * 3), 3));
      pGeo.setDrawRange(0, 0);
      const pLine = new THREE.Line(
        pGeo,
        new THREE.LineBasicMaterial({ color: 0x55d9e8, transparent: true, opacity: 0.58 })
      );
      pLine.visible = false;
      pLine.frustumCulled = false;
      scene.add(pLine);

      extraTrackPool.push({
        group: grp,
        droneMat: dMat,
        dronePoints: dPts,
        shellMat: sMat,
        shellPoints: sPts,
        ringMat: rMat,
        ring: rMesh,
        predLine: pLine,
      });
    }

    // Individual sensor observation markers
    const obsMarker1 = new THREE.Mesh(
      new THREE.SphereGeometry(0.45, 12, 12),
      new THREE.MeshBasicMaterial({ color: 0x568dff, transparent: true, opacity: 0.8 })
    );
    const obsMarker2 = new THREE.Mesh(
      new THREE.SphereGeometry(0.45, 12, 12),
      new THREE.MeshBasicMaterial({ color: 0xe8bb70, transparent: true, opacity: 0.8 })
    );
    const obsLine1 = createSignalLineMesh(0x568dff, 0.35, 0.4);
    const obsLine2 = createSignalLineMesh(0xe8bb70, 0.35, 0.4);
    scene.add(obsMarker1, obsMarker2, obsLine1, obsLine2);

    // Signal paths pool
    const signalLines: THREE.Line[] = [];
    for (let i = 0; i < MAX_SIGNAL_PATHS; i++) {
      const l = createSignalLineMesh(0x55d9e8, 0.48, 0.85);
      scene.add(l);
      signalLines.push(l);
    }

    const markerPool: THREE.Mesh[] = [];
    for (let i = 0; i < MAX_SIGNAL_PATHS; i++) {
      const m = new THREE.Mesh(
        new THREE.OctahedronGeometry(0.5, 0),
        new THREE.MeshBasicMaterial({ color: 0x568dff, transparent: true, opacity: 0.9 })
      );
      m.visible = false;
      scene.add(m);
      markerPool.push(m);
    }

    const makeDynamicTrail = (colorHex: number, opacity: number) => {
      const g = new THREE.BufferGeometry();
      const arr = new Float32Array(80 * 3);
      g.setAttribute("position", new THREE.BufferAttribute(arr, 3));
      g.setDrawRange(0, 0);
      const m = new THREE.LineBasicMaterial({
        color: colorHex,
        transparent: true,
        opacity,
      });
      const line = new THREE.Line(g, m);
      line.frustumCulled = false;
      scene.add(line);
      return line;
    };

    const droneTrailLine = makeDynamicTrail(0x929a9b, 0.32);
    const predictedLine = makeDynamicTrail(0x71e6ae, 0.72);

    // Raycasting for single-click concept explanation & double-click camera focus
    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let pointerDownPos = { x: 0, y: 0 };

    const pickHit = (clientX: number, clientY: number) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const targets = clickableObjects.map((c) => c.object);
      return raycaster.intersectObjects(targets, false)[0] ?? null;
    };

    const handlePointerDown = (e: PointerEvent) => {
      pointerDownPos = { x: e.clientX, y: e.clientY };
    };

    const handlePointerUp = (e: PointerEvent) => {
      if (e.button !== 0) return;
      const moved = Math.hypot(e.clientX - pointerDownPos.x, e.clientY - pointerDownPos.y);
      if (moved > 6) return;
      const hit = pickHit(e.clientX, e.clientY);
      if (hit) {
        const concept = hit.object.userData?.concept as ConceptId | undefined;
        if (concept) onSelectRef.current(concept);
      }
    };

    const handleDoubleClick = (e: MouseEvent) => {
      const hit = pickHit(e.clientX, e.clientY);
      if (hit) {
        const worldPt = new THREE.Vector3();
        hit.object.getWorldPosition(worldPt);
        camCtrl.focusOnPoint([worldPt.x, worldPt.y, worldPt.z], 24);
        const concept = hit.object.userData?.concept as ConceptId | undefined;
        if (concept) onSelectRef.current(concept);
      }
    };

    renderer.domElement.addEventListener("pointerdown", handlePointerDown);
    renderer.domElement.addEventListener("pointerup", handlePointerUp);
    renderer.domElement.addEventListener("dblclick", handleDoubleClick);

    const handleResize = () => {
      if (!container) return;
      const w = Math.max(1, container.clientWidth);
      const h = Math.max(1, container.clientHeight);
      const aspect = w / h;
      camera.fov = aspect < 1.3 ? 58 : 46;
      camera.aspect = aspect;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
      renderer.render(scene, camera);
    };
    const resizeObserver = new ResizeObserver(handleResize);
    resizeObserver.observe(container);
    window.addEventListener("resize", handleResize);

    let lastBuildingSignature = "";
    let lastParticleTier: ParticleTier = activeTier;
    let shaderChecked = false;
    let frameId = 0;
    const startWall = performance.now();
    let prevFrameWall = startWall;
    let lastUiSync = 0;

    const projectToScreen = (
      worldPos: Vec3,
      w: number,
      h: number
    ): { x: number; y: number; visible: boolean } => {
      const v = new THREE.Vector3(worldPos[0], worldPos[1], worldPos[2]);
      v.project(camera);
      const visible = v.z > -1 && v.z < 1;
      return {
        x: (v.x * 0.5 + 0.5) * w,
        y: (-v.y * 0.5 + 0.5) * h,
        visible,
      };
    };

    const animate = () => {
      frameId = requestAnimationFrame(animate);
      const now = performance.now();
      const dtSec = (now - prevFrameWall) * 0.001;
      prevFrameWall = now;
      const wallSec = (now - startWall) * 0.001;
      const s = stateRef.current;
      const cfg = configRef.current;
      const isStale = Boolean(s.telemetry.stale);
      const rm = reducedMotionRef.current || isStale ? 1.0 : 0.0;

      const nextTier: ParticleTier = cfg.particleTier ?? "full";
      if (nextTier !== lastParticleTier) {
        lastParticleTier = nextTier;
        const nb = PARTICLE_TIER_BUDGETS[nextTier];

        // Rebuild atmospheric field particles for new tier
        const npPos = new Float32Array(nb.field * 3);
        const npScale = new Float32Array(nb.field);
        const npPhase = new Float32Array(nb.field);
        for (let i = 0; i < nb.field; i++) {
          npPos[i * 3] = (Math.random() - 0.5) * 140;
          npPos[i * 3 + 1] = 1.0 + Math.random() * 34;
          npPos[i * 3 + 2] = (Math.random() - 0.5) * 120;
          npScale[i] = 1.1 + Math.random() * 2.1;
          npPhase[i] = Math.random() * Math.PI * 2;
        }
        const newFieldGeo = new THREE.BufferGeometry();
        newFieldGeo.setAttribute("position", new THREE.BufferAttribute(npPos, 3));
        newFieldGeo.setAttribute("aScale", new THREE.BufferAttribute(npScale, 1));
        newFieldGeo.setAttribute("aPhase", new THREE.BufferAttribute(npPhase, 1));
        particles.geometry.dispose();
        particles.geometry = newFieldGeo;

        // Rebuild drone & uncertainty shell point clouds for new tier
        droneParticleMesh.geometry.dispose();
        droneParticleMesh.geometry = buildDroneParticleCloud(nb.drone);
        uncertaintySphere.geometry.dispose();
        uncertaintySphere.geometry = buildUncertaintyShellCloud(nb.shell);

        const secDroneCount = Math.max(160, Math.floor(nb.drone * 0.55));
        const secShellCount = Math.max(96, Math.floor(nb.shell * 0.65));
        for (const slot of extraTrackPool) {
          slot.dronePoints.geometry.dispose();
          slot.dronePoints.geometry = buildDroneParticleCloud(secDroneCount);
          slot.shellPoints.geometry.dispose();
          slot.shellPoints.geometry = buildUncertaintyShellCloud(secShellCount);
        }
      }

      const bSig = `${nextTier}:${s.buildings.map((b) => b.id).join(",")}`;
      if (bSig !== lastBuildingSignature) {
        lastBuildingSignature = bSig;
        buildBuildings(s.buildings);
      }

      // Independent camera update (never mutates simulation state)
      camCtrl.update(dtSec, s, reducedMotionRef.current);

      txNode.group.position.set(s.transmitter.position[0], 0, s.transmitter.position[2]);
      txNode.core.position.y = s.transmitter.position[1];
      if (!rm) txNode.core.rotation.y = wallSec * 0.9;

      rx1Node.group.position.set(s.receivers[0].position[0], 0, s.receivers[0].position[2]);
      rx1Node.core.position.y = s.receivers[0].position[1];
      if (!rm) rx1Node.core.rotation.y = -wallSec * 0.7;

      const rx2Active = Boolean(s.receivers[1]?.active);
      rx2Node.group.visible = rx2Active;
      const servingGnbId = s.orchestration?.servingGnb ?? "gNB_primary";
      const multiGnbs = s.multiNetwork?.available ? s.multiNetwork.gnbs : [];
      const backupGnbState = multiGnbs.find((g) => g.gnb_id === "gNB_backup");
      const eastGnbState = multiGnbs.find((g) => g.gnb_id === "gNB_east");

      if (rx2Active) {
        rx2Node.group.position.set(s.receivers[1].position[0], 0, s.receivers[1].position[2]);
        rx2Node.core.position.y = s.receivers[1].position[1];
        const rx2Selected = servingGnbId === "gNB_backup";
        const rx2Hex =
          backupGnbState?.health === "OUTAGE"
            ? 0xe57d78
            : backupGnbState?.health === "DEGRADED"
              ? 0xe8bb70
              : rx2Selected
                ? 0x55d9e8
                : 0x71e6ae;
        (rx2Node.core.material as THREE.MeshBasicMaterial).color.setHex(rx2Hex);
        (rx2Node.ring.material as THREE.MeshBasicMaterial).color.setHex(rx2Hex);
        rx2Node.ring.scale.setScalar(rx2Selected ? 1.55 : 1.0);
        if (!rm) rx2Node.core.rotation.y = wallSec * (rx2Selected ? 1.4 : 0.7);
      }

      if (eastGnbState) {
        rx3Node.group.visible = true;
        rx3Node.group.position.set(eastGnbState.position[0], 0, eastGnbState.position[2]);
        rx3Node.core.position.y = eastGnbState.position[1];
        const rx3Selected = servingGnbId === "gNB_east";
        const rx3Hex =
          eastGnbState.health === "OUTAGE"
            ? 0xe57d78
            : eastGnbState.health === "DEGRADED"
              ? 0xe8bb70
              : rx3Selected
                ? 0x55d9e8
                : 0x8ad879;
        (rx3Node.core.material as THREE.MeshBasicMaterial).color.setHex(rx3Hex);
        (rx3Node.ring.material as THREE.MeshBasicMaterial).color.setHex(rx3Hex);
        rx3Node.ring.scale.setScalar(rx3Selected ? 1.55 : 1.0);
        if (!rm) rx3Node.core.rotation.y = wallSec * (rx3Selected ? 1.4 : 0.65);
      } else {
        rx3Node.group.visible = false;
      }

      const wfPos =
        servingGnbId === "gNB_backup" && rx2Active
          ? s.receivers[1].position
          : servingGnbId === "gNB_east" && eastGnbState
            ? eastGnbState.position
            : s.transmitter.position;
      wavefrontMesh.position.set(wfPos[0], wfPos[1], wfPos[2]);
      wavefrontMat.uniforms.uColor.value.setHex(servingGnbId === "gNB_backup" ? 0x71e6ae : 0x55d9e8);
      wavefrontMat.uniforms.uTime.value = wallSec;
      wavefrontMat.uniforms.uReducedMotion.value = rm;

      particleMat.uniforms.uTime.value = wallSec;
      particleMat.uniforms.uReducedMotion.value = rm;
      urbanMat.uniforms.uTime.value = wallSec;
      urbanMat.uniforms.uReducedMotion.value = rm;
      droneMat.uniforms.uTime.value = wallSec;
      droneMat.uniforms.uReducedMotion.value = rm;
      shellMat.uniforms.uTime.value = wallSec;
      shellMat.uniforms.uReducedMotion.value = rm;

      droneGroup.position.set(s.drone.position[0], s.drone.position[1], s.drone.position[2]);
      droneGroup.rotation.y = -s.drone.headingRad;

      const fused = s.fusedEstimate;
      reticleGroup.position.set(fused.position[0], fused.position[1], fused.position[2]);
      const advS = s.orchestration?.advisoryState;
      const leadTrkStatus = s.orchestration?.tracks?.[0]?.status;
      const trackColor = isStale
        ? 0x929a9b
        : leadTrkStatus === "LOST" || advS === "CRITICAL"
          ? 0xe57d78
          : leadTrkStatus === "TENTATIVE" || advS === "CAUTION" || fused.confidence < 0.72
            ? 0xe8bb70
            : 0x71e6ae;
      droneMat.uniforms.uAlpha.value = isStale ? 0.45 : leadTrkStatus === "LOST" ? 0.52 : 0.94;
      reticleRingMat.color.setHex(trackColor);
      reticleRingMat.opacity = isStale ? 0.35 : leadTrkStatus === "LOST" ? 0.42 : 0.78;
      shellMat.uniforms.uTintOverride.value.setHex(trackColor);
      shellMat.uniforms.uAlpha.value = isStale ? 0.25 : 0.65;
      uncertaintySphere.scale.setScalar(Math.max(0.45, fused.uncertaintyRadiusM * 0.65));
      if (!rm) {
        reticleRing.rotation.z = wallSec * 0.8;
      }

      // Render secondary fused tracks (indices 1..MAX_EXTRA_TRACKS) or Phase 8.8 multi-drone entities
      const allOrchTracks = s.orchestration?.tracks ?? [];
      const multiExtraDrones =
        allOrchTracks.length <= 1 && s.multiNetwork?.available
          ? s.multiNetwork.drones.filter((d) => d.entity_id !== "UAV_01")
          : [];
      for (let ti = 0; ti < MAX_EXTRA_TRACKS; ti++) {
        const slot = extraTrackPool[ti];
        const trk = allOrchTracks[ti + 1];
        const md = !trk ? multiExtraDrones[ti] : undefined;
        if (!trk && !md) {
          slot.group.visible = false;
          slot.predLine.visible = false;
          continue;
        }
        slot.group.visible = true;
        if (trk) {
          const pos = munichToScene(trk.position_m);
          slot.group.position.set(pos[0], pos[1], pos[2]);
          const vx = Number(trk.velocity_mps?.[0] ?? 0);
          const vz = Number(trk.velocity_mps?.[1] ?? 0);
          const heading = Math.hypot(vx, vz) > 0.1 ? Math.atan2(vz, vx) : 0;
          slot.dronePoints.rotation.y = -heading;

          const stColor = isStale
            ? 0x929a9b
            : trk.status === "CONFIRMED"
              ? 0x55d9e8
              : trk.status === "TENTATIVE"
                ? 0xe8bb70
                : 0xe57d78;
          const stAlpha = isStale ? 0.35 : trk.status === "CONFIRMED" ? 0.88 : trk.status === "TENTATIVE" ? 0.68 : 0.44;
          slot.droneMat.uniforms.uTime.value = wallSec;
          slot.droneMat.uniforms.uReducedMotion.value = rm;
          slot.droneMat.uniforms.uTintOverride.value.setHex(stColor);
          slot.droneMat.uniforms.uAlpha.value = stAlpha;

          slot.shellMat.uniforms.uTime.value = wallSec;
          slot.shellMat.uniforms.uReducedMotion.value = rm;
          slot.shellMat.uniforms.uTintOverride.value.setHex(stColor);
          slot.shellMat.uniforms.uAlpha.value = stAlpha * 0.62;
          slot.shellPoints.scale.setScalar(Math.max(0.45, Number(trk.position_uncertainty_m ?? 1.5) * 0.65));

          slot.ringMat.color.setHex(stColor);
          slot.ringMat.opacity = stAlpha * 0.8;
          if (!rm) slot.ring.rotation.z = -wallSec * 0.7;

          const predMap = trk.predicted_trajectory_m;
          if (cfg.showTrajectory && predMap) {
            const pPts: Vec3[] = [pos];
            for (const hk of ["250", "500", "1000"]) {
              const p = predMap[hk];
              if (Array.isArray(p) && p.length >= 3) pPts.push(munichToScene(p));
            }
            if (pPts.length >= 2) {
              slot.predLine.visible = true;
              const pAttr = slot.predLine.geometry.getAttribute("position") as THREE.BufferAttribute;
              for (let pi = 0; pi < pPts.length; pi++) {
                pAttr.setXYZ(pi, pPts[pi][0], pPts[pi][1], pPts[pi][2]);
              }
              pAttr.needsUpdate = true;
              slot.predLine.geometry.setDrawRange(0, pPts.length);
              (slot.predLine.material as THREE.LineBasicMaterial).color.setHex(stColor);
            } else {
              slot.predLine.visible = false;
            }
          } else {
            slot.predLine.visible = false;
          }
        } else if (md) {
          slot.group.position.set(md.position[0], md.position[1], md.position[2]);
          const mdColor = isStale
            ? 0x929a9b
            : md.geomLos
              ? 0x55d9e8
              : 0xe8bb70;
          const mdAlpha = isStale ? 0.35 : 0.86;
          slot.droneMat.uniforms.uTime.value = wallSec;
          slot.droneMat.uniforms.uReducedMotion.value = rm;
          slot.droneMat.uniforms.uTintOverride.value.setHex(mdColor);
          slot.droneMat.uniforms.uAlpha.value = mdAlpha;

          slot.shellMat.uniforms.uTime.value = wallSec;
          slot.shellMat.uniforms.uReducedMotion.value = rm;
          slot.shellMat.uniforms.uTintOverride.value.setHex(mdColor);
          slot.shellMat.uniforms.uAlpha.value = 0.45;
          slot.shellPoints.scale.setScalar(0.8);

          slot.ringMat.color.setHex(mdColor);
          slot.ringMat.opacity = 0.72;
          if (!rm) slot.ring.rotation.z = -wallSec * 0.7;

          const servGnb = multiGnbs.find((g) => g.gnb_id === md.servingGnbId);
          if (cfg.showSignalPaths && servGnb) {
            slot.predLine.visible = true;
            const pAttr = slot.predLine.geometry.getAttribute("position") as THREE.BufferAttribute;
            pAttr.setXYZ(0, servGnb.position[0], servGnb.position[1], servGnb.position[2]);
            pAttr.setXYZ(1, md.position[0], md.position[1], md.position[2]);
            pAttr.needsUpdate = true;
            slot.predLine.geometry.setDrawRange(0, 2);
            (slot.predLine.material as THREE.LineBasicMaterial).color.setHex(
              md.congestionOffloaded ? 0x71e6ae : mdColor
            );
          } else {
            slot.predLine.visible = false;
          }
        }
      }

      const showDual = cfg.enableSecondReceiver && s.sensorObservations.length >= 2;
      obsMarker1.visible = showDual;
      obsMarker2.visible = showDual;
      obsLine1.visible = showDual && cfg.showSignalPaths;
      obsLine2.visible = showDual && cfg.showSignalPaths;
      if (showDual) {
        const o1 = s.sensorObservations[0];
        const o2 = s.sensorObservations[1];
        obsMarker1.position.set(...o1.estimatedTargetPos);
        obsMarker2.position.set(...o2.estimatedTargetPos);
        updateSegmentedLine(obsLine1, [o1.estimatedTargetPos, fused.position], 12);
        updateSegmentedLine(obsLine2, [o2.estimatedTargetPos, fused.position], 12);
        (obsLine1.material as THREE.ShaderMaterial).uniforms.uTime.value = wallSec;
        (obsLine2.material as THREE.ShaderMaterial).uniforms.uTime.value = wallSec;
      }

      for (let i = 0; i < MAX_SIGNAL_PATHS; i++) {
        const line = signalLines[i];
        const marker = markerPool[i];
        const path = cfg.showSignalPaths ? s.signalPaths[i] : undefined;
        if (!path) {
          line.visible = false;
          marker.visible = false;
          continue;
        }
        updateSegmentedLine(line, path.points, 42);
        const mat = line.material as THREE.ShaderMaterial;
        mat.uniforms.uTime.value = wallSec;
        mat.uniforms.uReducedMotion.value = rm;

        let color = 0x55d9e8;
        let speed = 0.85;
        let obT = 2.0;
        let highlight = 0.0;

        if (path.redirected) {
          color = 0x71e6ae;
          speed = 1.15;
          highlight = 1.0;
        } else if (path.degrading) {
          color = 0xe8bb70;
          speed = 0.65;
          obT = 0.78;
          highlight = 0.65;
        } else if (path.kind === "direct") {
          color = 0x55d9e8;
          speed = 0.92;
          if (cfg.selectedConcept === "direct") highlight = 1.0;
        } else if (path.kind === "reflected") {
          color = 0x568dff;
          speed = 0.72;
          if (cfg.selectedConcept === "reflected") highlight = 1.0;
        } else if (path.kind === "obstructed") {
          color = 0xe57d78;
          speed = 0.55;
          obT = 0.45;
          if (cfg.selectedConcept === "obstruction") highlight = 1.0;
        }

        mat.uniforms.uColor.value.setHex(color);
        mat.uniforms.uPulseSpeed.value = speed;
        mat.uniforms.uObstructionT.value = obT;
        mat.uniforms.uHighlight.value = highlight;
        mat.uniforms.uBaseOpacity.value = isStale ? 0.16 : path.redirected ? 0.72 : 0.48;

        if (path.obstructionPoint) {
          marker.visible = true;
          marker.position.set(...path.obstructionPoint);
          (marker.material as THREE.MeshBasicMaterial).color.setHex(0xe57d78);
        } else if (path.bouncePoint && path.points.length >= 3) {
          marker.visible = true;
          marker.position.set(...path.bouncePoint);
          (marker.material as THREE.MeshBasicMaterial).color.setHex(0x568dff);
        } else {
          marker.visible = false;
        }
      }

      const updateTrail = (line: THREE.Line, pts: Vec3[], visible: boolean) => {
        if (!visible || pts.length < 2) {
          line.visible = false;
          return;
        }
        line.visible = true;
        const pos = line.geometry.getAttribute("position") as THREE.BufferAttribute;
        const count = Math.min(pts.length, 75);
        for (let i = 0; i < count; i++) {
          pos.setXYZ(i, pts[i][0], pts[i][1], pts[i][2]);
        }
        pos.needsUpdate = true;
        line.geometry.setDrawRange(0, count);
      };

      updateTrail(droneTrailLine, s.drone.trail, cfg.showTrajectory);
      updateTrail(
        predictedLine,
        [fused.position, ...s.drone.predictedTrajectory],
        cfg.showTrajectory
      );

      renderer.render(scene, camera);

      if (!shaderChecked) {
        shaderChecked = true;
        const gl = renderer.getContext();
        if (gl.isContextLost()) {
          onWebGLErrorRef.current();
          return;
        }
        const programs = (renderer.info as any)?.programs as Array<any> | undefined;
        if (Array.isArray(programs)) {
          for (const p of programs) {
            if (p?.diagnostics && p.diagnostics.runnable === false) {
              onWebGLErrorRef.current();
              return;
            }
          }
        }
      }

      // Update projected HTML labels & axis gizmo at ~20Hz
      if (now - lastUiSync > 50) {
        lastUiSync = now;
        const w = container.clientWidth;
        const h = container.clientHeight;
        const nextLabels: ProjectedLabel[] = [];

        const txRxSame =
          Math.hypot(
            s.transmitter.position[0] - s.receivers[0].position[0],
            s.transmitter.position[2] - s.receivers[0].position[2]
          ) < 1.0;

        if (txRxSame) {
          const gnbWorld: Vec3 = [
            s.transmitter.position[0],
            s.transmitter.position[1] + 2.6,
            s.transmitter.position[2],
          ];
          nextLabels.push({
            id: "tx_rx1",
            text: "PRIMARY gNB (TX / MONO RX)",
            subtext: `28 GHz · ${s.sensorObservations[0]?.snrDb.toFixed(1) ?? "--"} dB SNR`,
            ...projectToScreen(gnbWorld, w, h),
            accent: "#55D9E8",
            concept: "direct",
            worldPos: s.transmitter.position,
          });
        } else {
          const txWorld: Vec3 = [
            s.transmitter.position[0],
            s.transmitter.position[1] + 2.5,
            s.transmitter.position[2],
          ];
          nextLabels.push({
            id: "tx",
            text: "TRANSMITTER",
            subtext: "28 GHz Source",
            ...projectToScreen(txWorld, w, h),
            accent: "#55D9E8",
            concept: "direct",
            worldPos: s.transmitter.position,
          });

          const rx1World: Vec3 = [
            s.receivers[0].position[0],
            s.receivers[0].position[1] + 2.5,
            s.receivers[0].position[2],
          ];
          nextLabels.push({
            id: "rx1",
            text: "RECEIVER",
            subtext: `${s.sensorObservations[0]?.snrDb.toFixed(1) ?? "--"} dB SNR`,
            ...projectToScreen(rx1World, w, h),
            accent: "#568DFF",
            concept: "reflected",
            worldPos: s.receivers[0].position,
          });
        }

        if (rx2Active) {
          const rx2World: Vec3 = [
            s.receivers[1].position[0],
            s.receivers[1].position[1] + 2.5,
            s.receivers[1].position[2],
          ];
          nextLabels.push({
            id: "rx2",
            text: servingGnbId === "gNB_backup" ? "BACKUP gNB · SERVING" : "gNB_backup",
            subtext:
              backupGnbState?.health && backupGnbState.health !== "ONLINE"
                ? `Health: ${backupGnbState.health}`
                : "Backup Bistatic / HO",
            ...projectToScreen(rx2World, w, h),
            accent:
              backupGnbState?.health === "OUTAGE"
                ? "#E57D78"
                : servingGnbId === "gNB_backup"
                  ? "#55D9E8"
                  : "#71E6AE",
            concept: "fusion",
            worldPos: s.receivers[1].position,
          });
        }

        if (eastGnbState) {
          const rx3World: Vec3 = [
            eastGnbState.position[0],
            eastGnbState.position[1] + 2.5,
            eastGnbState.position[2],
          ];
          nextLabels.push({
            id: "rx3",
            text: "gNB_east",
            subtext: `${eastGnbState.health} · cap ${eastGnbState.max_drones}`,
            ...projectToScreen(rx3World, w, h),
            accent:
              eastGnbState.health === "OUTAGE"
                ? "#E57D78"
                : eastGnbState.health === "DEGRADED"
                  ? "#E8BB70"
                  : "#8AD879",
            concept: "fusion",
            worldPos: eastGnbState.position,
          });
        }

        const droneWorld: Vec3 = [
          fused.position[0],
          fused.position[1] + 2.6,
          fused.position[2],
        ];
        const leadId = allOrchTracks[0]?.track_id;
        nextLabels.push({
          id: "drone",
          text: isStale
            ? "TELEMETRY STALE"
            : leadId
              ? `${leadId} · ${leadTrkStatus ?? s.telemetry.trackingStatus}`
              : s.telemetry.trackingStatus,
          subtext: `${s.telemetry.trackingConfidencePct}% conf · ±${fused.uncertaintyRadiusM.toFixed(1)}m`,
          ...projectToScreen(droneWorld, w, h),
          accent: isStale
            ? "#929A9B"
            : leadTrkStatus === "LOST"
              ? "#E57D78"
              : fused.confidence >= 0.72
                ? "#71E6AE"
                : "#E8BB70",
          concept: cfg.enableSecondReceiver ? "fusion" : "tracking",
          worldPos: s.drone.position,
        });

        for (let ti = 1; ti < Math.min(allOrchTracks.length, MAX_EXTRA_TRACKS + 1); ti++) {
          const trk = allOrchTracks[ti];
          const tPos = munichToScene(trk.position_m);
          nextLabels.push({
            id: `trk_${trk.track_id}`,
            text: `${trk.track_id} · ${trk.status}`,
            subtext: `${Math.round(Number(trk.track_confidence ?? 0) * 100)}% · ±${Number(trk.position_uncertainty_m ?? 0).toFixed(1)}m`,
            ...projectToScreen([tPos[0], tPos[1] + 2.4, tPos[2]], w, h),
            accent: trk.status === "CONFIRMED" ? "#55D9E8" : trk.status === "TENTATIVE" ? "#E8BB70" : "#E57D78",
            concept: "fusion",
            worldPos: tPos,
          });
        }

        if (allOrchTracks.length <= 1 && s.multiNetwork?.available) {
          s.multiNetwork.drones
            .filter((d) => d.entity_id !== "UAV_01")
            .slice(0, MAX_EXTRA_TRACKS)
            .forEach((md) => {
              nextLabels.push({
                id: `md_${md.entity_id}`,
                text: `${md.entity_id} · ${md.servingGnbId}`,
                subtext: `${md.beamLabel} · ${md.estimatedMarginDb.toFixed(1)} dB`,
                ...projectToScreen([md.position[0], md.position[1] + 2.4, md.position[2]], w, h),
                accent: md.geomLos ? "#55D9E8" : "#E8BB70",
                concept: "fusion",
                worldPos: md.position,
              });
            });
        }

        setLabels(nextLabels);
        setAxes(camCtrl.getOrientationAxes());
      }
    };

    animate();

    return () => {
      // Save camera pose when unmounting (e.g. switching 3D -> 2D) so switching back restores it
      savedPoseRef.current = camCtrl.getSavedPose();
      cameraCtrlRef.current = null;
      cancelAnimationFrame(frameId);
      resizeObserver.disconnect();
      window.removeEventListener("resize", handleResize);
      renderer.domElement.removeEventListener("webglcontextlost", handleContextLost, false);
      renderer.domElement.removeEventListener("pointerdown", handlePointerDown);
      renderer.domElement.removeEventListener("pointerup", handlePointerUp);
      renderer.domElement.removeEventListener("dblclick", handleDoubleClick);
      camCtrl.dispose();
      scene.traverse((obj) => {
        if ((obj as THREE.Mesh).geometry) (obj as THREE.Mesh).geometry.dispose();
        if ((obj as THREE.Mesh).material) {
          const mat = (obj as THREE.Mesh).material;
          if (Array.isArray(mat)) mat.forEach((m) => m.dispose());
          else mat.dispose();
        }
      });
      renderer.dispose();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, []);

  const handleTouchMove = useCallback((input: TouchMoveInput) => {
    cameraCtrlRef.current?.setTouchInput(input);
  }, []);

  const isLookMode =
    config.camera.mode === "first_person" || config.camera.mode === "free";

  return (
    <div
      ref={containerRef}
      className="sim-viewport"
      role="region"
      aria-label="Interactive 3D wireless sensing simulation"
      onContextMenu={(e) => e.preventDefault()}
    >
      {/* Projected crisp scientific markers (single click explains, double click focuses camera) */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          pointerEvents: "none",
          overflow: "hidden",
        }}
      >
        {labels.map((lbl) =>
          lbl.visible ? (
            <button
              key={lbl.id}
              type="button"
              onClick={() => lbl.concept && onSelectConcept(lbl.concept)}
              onDoubleClick={() => cameraCtrlRef.current?.focusOnPoint(lbl.worldPos, 24)}
              title="Click for explanation · Double-click to focus camera"
              style={{
                position: "absolute",
                left: 0,
                top: 0,
                transform: `translate3d(${lbl.x}px, ${lbl.y}px, 0) translate(-50%, -100%)`,
                pointerEvents: "auto",
                cursor: "pointer",
                background: "rgba(12, 17, 20, 0.78)",
                border: `1px solid ${lbl.accent}55`,
                borderRadius: "8px",
                padding: "4px 9px",
                backdropFilter: "blur(10px)",
                display: "flex",
                flexDirection: "column",
                alignItems: "flex-start",
                gap: "1px",
                textAlign: "left",
                color: "#F1F2EF",
                whiteSpace: "nowrap",
              }}
            >
              <span
                className="mono"
                style={{
                  fontSize: "10px",
                  letterSpacing: "0.1em",
                  color: lbl.accent,
                  fontWeight: 600,
                }}
              >
                {lbl.text}
              </span>
              {lbl.subtext && (
                <span className="mono" style={{ fontSize: "9.5px", color: "#929A9B" }}>
                  {lbl.subtext}
                </span>
              )}
            </button>
          ) : null
        )}
      </div>

      {/* Subtle Axis Orientation Gizmo */}
      <OrientationGizmo axes={axes} onResetCamera={onResetCamera} />

      {/* First-Person / Free Camera exploration instruction pill */}
      {isLookMode && (
        <div className="fp-hint glass-panel mono" role="status">
          {config.camera.mode === "first_person" ? (
            <>
              <span>
                {pointerLocked
                  ? "Pointer Locked · Esc to release"
                  : "First Person · Drag to look · WASD/QE"}
              </span>
              {!pointerLocked && (
                <button
                  type="button"
                  className="pov-btn active"
                  style={{ padding: "2px 8px", fontSize: 10 }}
                  onClick={() => cameraCtrlRef.current?.requestPointerLock()}
                >
                  Lock Cursor
                </button>
              )}
            </>
          ) : (
            <span>Free Camera · Drag to look · WASD/QE · Scroll dolly</span>
          )}
        </div>
      )}

      {/* Optional compact touch movement pad for First-Person / Free Camera on touch screens */}
      {isLookMode && (
        <div className="touch-nav-pad glass-panel" aria-label="Touch movement controls">
          <button
            type="button"
            aria-label="Move forward"
            onPointerDown={() => handleTouchMove({ forward: 1, right: 0, up: 0 })}
            onPointerUp={() => handleTouchMove({ forward: 0, right: 0, up: 0 })}
            onPointerLeave={() => handleTouchMove({ forward: 0, right: 0, up: 0 })}
          >
            ↑
          </button>
          <div style={{ display: "flex", gap: 4 }}>
            <button
              type="button"
              aria-label="Move left"
              onPointerDown={() => handleTouchMove({ forward: 0, right: -1, up: 0 })}
              onPointerUp={() => handleTouchMove({ forward: 0, right: 0, up: 0 })}
              onPointerLeave={() => handleTouchMove({ forward: 0, right: 0, up: 0 })}
            >
              ←
            </button>
            <button
              type="button"
              aria-label="Move backward"
              onPointerDown={() => handleTouchMove({ forward: -1, right: 0, up: 0 })}
              onPointerUp={() => handleTouchMove({ forward: 0, right: 0, up: 0 })}
              onPointerLeave={() => handleTouchMove({ forward: 0, right: 0, up: 0 })}
            >
              ↓
            </button>
            <button
              type="button"
              aria-label="Move right"
              onPointerDown={() => handleTouchMove({ forward: 0, right: 1, up: 0 })}
              onPointerUp={() => handleTouchMove({ forward: 0, right: 0, up: 0 })}
              onPointerLeave={() => handleTouchMove({ forward: 0, right: 0, up: 0 })}
            >
              →
            </button>
          </div>
          <div style={{ display: "flex", gap: 4 }}>
            <button
              type="button"
              aria-label="Move up"
              onPointerDown={() => handleTouchMove({ forward: 0, right: 0, up: 1 })}
              onPointerUp={() => handleTouchMove({ forward: 0, right: 0, up: 0 })}
              onPointerLeave={() => handleTouchMove({ forward: 0, right: 0, up: 0 })}
            >
              +Y
            </button>
            <button
              type="button"
              aria-label="Move down"
              onPointerDown={() => handleTouchMove({ forward: 0, right: 0, up: -1 })}
              onPointerUp={() => handleTouchMove({ forward: 0, right: 0, up: 0 })}
              onPointerLeave={() => handleTouchMove({ forward: 0, right: 0, up: 0 })}
            >
              −Y
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
