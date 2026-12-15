import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type {
  CameraMode,
  CameraSettings,
  SavedCameraPose,
  SimulationState,
  Vec3,
} from "./types";

export const CAMERA_BOUNDS = {
  minX: -78,
  maxX: 78,
  minY: 1.6,
  maxY: 135,
  minZ: -68,
  maxZ: 68,
} as const;

export interface TouchMoveInput {
  forward: number; // -1..1
  right: number; // -1..1
  up: number; // -1..1
}

export interface AxisProjection {
  label: "X" | "Y" | "Z";
  x: number;
  y: number;
  z: number;
  color: string;
}

function clamp(v: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, v));
}

function clampToBounds(v: THREE.Vector3): void {
  v.x = clamp(v.x, CAMERA_BOUNDS.minX, CAMERA_BOUNDS.maxX);
  v.y = clamp(v.y, CAMERA_BOUNDS.minY, CAMERA_BOUNDS.maxY);
  v.z = clamp(v.z, CAMERA_BOUNDS.minZ, CAMERA_BOUNDS.maxZ);
}

function resolveFollowPosition(
  simState: SimulationState,
  followEntityId?: string | null
): Vec3 {
  if (followEntityId && simState.multiNetwork?.available) {
    const match = simState.multiNetwork.drones.find((d) => d.entity_id === followEntityId);
    if (match) return match.position;
  }
  return simState.drone.position;
}

function resolveGnbPosition(
  simState: SimulationState,
  followGnbId?: string | null
): Vec3 {
  if (followGnbId && simState.multiNetwork?.available) {
    const g = simState.multiNetwork.gnbs.find((x) => x.gnb_id === followGnbId);
    if (g) return g.position;
  }
  if (followGnbId === "gNB_backup" && simState.receivers[1]) {
    return simState.receivers[1].position;
  }
  return simState.transmitter.position;
}

/**
 * Computes starting camera pose for each perspective mode.
 * These are starting configurations only — the user can freely move/adjust afterward.
 */
export function computeModeStartPose(
  mode: CameraMode,
  simState: SimulationState,
  isFocused: boolean,
  followEntityId?: string | null,
  followGnbId?: string | null
): { position: THREE.Vector3; target: THREE.Vector3; yaw: number; pitch: number } {
  const dp = resolveFollowPosition(simState, followEntityId);
  const gp = resolveGnbPosition(simState, followGnbId);
  const heading = simState.drone.headingRad;
  const fwdX = Math.cos(heading);
  const fwdZ = Math.sin(heading);

  let position: THREE.Vector3;
  let target: THREE.Vector3;

  switch (mode) {
    case "first_person":
      // Inside the urban corridor near ground/eye level facing the TX & central tower
      position = new THREE.Vector3(-18, 4.2, 22);
      target = new THREE.Vector3(-4, 7.5, -2);
      break;
    case "free":
      position = new THREE.Vector3(-28, 18, 36);
      target = new THREE.Vector3(4, 9, -4);
      break;
    case "top":
      position = new THREE.Vector3(0, 112, 12);
      target = new THREE.Vector3(0, 2, 0);
      break;
    case "side":
      position = new THREE.Vector3(-82, 22, 6);
      target = new THREE.Vector3(0, 11, 0);
      break;
    case "gnb_follow": {
      const toDrone = new THREE.Vector3(dp[0] - gp[0], dp[1] - gp[1], dp[2] - gp[2]);
      if (toDrone.lengthSq() < 1) toDrone.set(0, -4, 18);
      toDrone.normalize();
      position = new THREE.Vector3(
        gp[0] - toDrone.x * 8,
        Math.max(5.5, gp[1] + 5.5),
        gp[2] - toDrone.z * 8
      );
      target = new THREE.Vector3(dp[0], dp[1], dp[2]);
      break;
    }
    case "follow":
      position = new THREE.Vector3(
        dp[0] - fwdX * 16,
        Math.max(3.5, dp[1] + 6.5),
        dp[2] - fwdZ * 16
      );
      target = new THREE.Vector3(dp[0], dp[1], dp[2]);
      break;
    case "orbit":
    default:
      position = new THREE.Vector3(-10, 56, 108);
      target = new THREE.Vector3(
        isFocused ? 0 : -7,
        isFocused ? 8 : 15,
        isFocused ? 2 : -4
      );
      break;
  }

  const dir = new THREE.Vector3().subVectors(target, position).normalize();
  const yaw = Math.atan2(-dir.x, -dir.z);
  const pitch = Math.asin(clamp(dir.y, -0.98, 0.98));

  return { position, target, yaw, pitch };
}

/**
 * Independent 3D camera controller managing Orbit, First-Person, Free Camera,
 * Top View, and Follow Object modes without touching simulation state.
 */
export class AetherCameraController {
  public readonly camera: THREE.PerspectiveCamera;
  public readonly controls: OrbitControls;
  private readonly domElement: HTMLElement;

  private mode: CameraMode = "orbit";
  private settings: CameraSettings;
  private yaw = 0;
  private pitch = -0.35;
  private velocity = new THREE.Vector3();
  private keysPressed = new Set<string>();
  private touchInput: TouchMoveInput = { forward: 0, right: 0, up: 0 };

  private isLookDragging = false;
  private lastPointer = { x: 0, y: 0 };
  private pointerLocked = false;
  private onPointerLockChange?: (locked: boolean) => void;

  private transition = {
    active: false,
    goalPos: new THREE.Vector3(),
    goalTarget: new THREE.Vector3(),
    goalYaw: 0,
    goalPitch: 0,
  };

  private prevDronePos: Vec3 | null = null;
  private lastFocusedState: boolean;
  private lastResetNonce: number;

  // Reusable math temporaries (zero per-frame GC allocation)
  private readonly _euler = new THREE.Euler(0, 0, 0, "YXZ");
  private readonly _forward = new THREE.Vector3();
  private readonly _right = new THREE.Vector3();
  private readonly _up = new THREE.Vector3(0, 1, 0);
  private readonly _moveDir = new THREE.Vector3();
  private readonly _invQuat = new THREE.Quaternion();

  constructor(
    camera: THREE.PerspectiveCamera,
    domElement: HTMLElement,
    initialSettings: CameraSettings,
    initialSimState: SimulationState,
    isFocused: boolean,
    savedPose: SavedCameraPose | null,
    onPointerLockChange?: (locked: boolean) => void
  ) {
    this.camera = camera;
    this.domElement = domElement;
    this.settings = { ...initialSettings };
    this.mode = initialSettings.mode;
    this.lastFocusedState = isFocused;
    this.lastResetNonce = initialSettings.resetNonce;
    this.onPointerLockChange = onPointerLockChange;

    this.controls = new OrbitControls(camera, domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.065;
    this.controls.screenSpacePanning = true;
    this.controls.minPolarAngle = 0.05;
    this.controls.maxPolarAngle = Math.PI * 0.86;
    this.controls.minDistance = 6;
    this.controls.maxDistance = 175;
    this.controls.mouseButtons = {
      LEFT: THREE.MOUSE.ROTATE,
      MIDDLE: THREE.MOUSE.PAN,
      RIGHT: THREE.MOUSE.PAN,
    };
    this.controls.touches = {
      ONE: THREE.TOUCH.ROTATE,
      TWO: THREE.TOUCH.DOLLY_PAN,
    };

    if (savedPose && savedPose.mode === initialSettings.mode) {
      this.camera.position.set(...savedPose.position);
      this.controls.target.set(...savedPose.target);
      this.yaw = savedPose.yaw;
      this.pitch = savedPose.pitch;
      clampToBounds(this.camera.position);
    } else {
      const start = computeModeStartPose(initialSettings.mode, initialSimState, isFocused);
      this.camera.position.copy(start.position);
      this.controls.target.copy(start.target);
      this.yaw = start.yaw;
      this.pitch = start.pitch;
    }

    this.syncControlsEnabled();
    this.controls.update();
    this.prevDronePos = [...initialSimState.drone.position];

    this.bindEvents();
  }

  private isLookMode(): boolean {
    return this.mode === "first_person" || this.mode === "free";
  }

  private syncControlsEnabled(): void {
    const lookMode = this.isLookMode();
    this.controls.enabled = !lookMode;
    this.controls.zoomSpeed = this.settings.zoomSpeed;
    this.controls.rotateSpeed = 0.72 * Math.sqrt(this.settings.moveSensitivity);
    this.controls.panSpeed = 0.85 * this.settings.moveSensitivity;

    if (lookMode) {
      // Derive yaw/pitch smoothly from current camera look direction
      const dir = new THREE.Vector3();
      this.camera.getWorldDirection(dir);
      this.yaw = Math.atan2(-dir.x, -dir.z);
      this.pitch = clamp(Math.asin(clamp(dir.y, -0.98, 0.98)), -1.42, 1.42);
      if (this.mode === "first_person") {
        this.camera.position.y = clamp(this.camera.position.y, 1.8, 36);
      }
    } else {
      // Ensure OrbitControls target lies cleanly in front of camera if coming from lookMode
      const dir = new THREE.Vector3();
      this.camera.getWorldDirection(dir);
      const dist = this.camera.position.distanceTo(this.controls.target);
      if (dist < 4 || dist > 160) {
        this.controls.target.copy(this.camera.position).addScaledVector(dir, 26);
      }
      if (this.pointerLocked && document.pointerLockElement === this.domElement) {
        document.exitPointerLock?.();
      }
    }
  }

  public setTouchInput(input: TouchMoveInput): void {
    this.touchInput = input;
  }

  public requestPointerLock(): void {
    if (this.mode !== "first_person") return;
    try {
      this.domElement.requestPointerLock?.();
    } catch {
      // Ignore if browser rejects pointer lock
    }
  }

  public exitPointerLock(): void {
    if (document.pointerLockElement === this.domElement) {
      document.exitPointerLock?.();
    }
  }

  public focusOnPoint(point: Vec3, distance = 22): void {
    if (this.isLookMode()) {
      const targetVec = new THREE.Vector3(...point);
      const dir = new THREE.Vector3().subVectors(targetVec, this.camera.position).normalize();
      this.transition.goalYaw = Math.atan2(-dir.x, -dir.z);
      this.transition.goalPitch = clamp(Math.asin(clamp(dir.y, -0.98, 0.98)), -1.4, 1.4);
      this.transition.goalTarget.copy(targetVec);
      this.transition.goalPos.copy(targetVec).addScaledVector(dir, -distance);
      clampToBounds(this.transition.goalPos);
      this.transition.active = true;
      return;
    }

    const targetVec = new THREE.Vector3(...point);
    const offset = new THREE.Vector3()
      .subVectors(this.camera.position, this.controls.target)
      .normalize()
      .multiplyScalar(distance);
    if (offset.lengthSq() < 1) offset.set(-14, 10, 14);
    this.transition.goalTarget.copy(targetVec);
    this.transition.goalPos.copy(targetVec).add(offset);
    clampToBounds(this.transition.goalPos);
    this.transition.active = true;
  }

  public applySettings(
    nextSettings: CameraSettings,
    simState: SimulationState,
    isFocused: boolean
  ): void {
    const modeChanged = nextSettings.mode !== this.mode;
    const resetTriggered = nextSettings.resetNonce !== this.lastResetNonce;
    const entityChanged =
      nextSettings.mode === "follow" &&
      nextSettings.followEntityId !== this.settings.followEntityId;
    const gnbChanged =
      nextSettings.mode === "gnb_follow" &&
      nextSettings.followGnbId !== this.settings.followGnbId;
    this.settings = { ...nextSettings };

    if (modeChanged || resetTriggered || entityChanged || gnbChanged) {
      this.mode = nextSettings.mode;
      this.lastResetNonce = nextSettings.resetNonce;
      this.velocity.set(0, 0, 0);

      const pose = computeModeStartPose(
        this.mode,
        simState,
        isFocused,
        nextSettings.followEntityId,
        nextSettings.followGnbId
      );
      this.transition.goalPos.copy(pose.position);
      this.transition.goalTarget.copy(pose.target);
      this.transition.goalYaw = pose.yaw;
      this.transition.goalPitch = pose.pitch;
      this.transition.active = true;
      this.prevDronePos = [...resolveFollowPosition(simState, nextSettings.followEntityId)];

      this.syncControlsEnabled();
    } else {
      this.controls.zoomSpeed = nextSettings.zoomSpeed;
      this.controls.rotateSpeed = 0.72 * Math.sqrt(nextSettings.moveSensitivity);
      this.controls.panSpeed = 0.85 * nextSettings.moveSensitivity;

      if (isFocused !== this.lastFocusedState && this.mode === "orbit") {
        this.lastFocusedState = isFocused;
        const pose = computeModeStartPose("orbit", simState, isFocused);
        this.transition.goalPos.copy(pose.position);
        this.transition.goalTarget.copy(pose.target);
        this.transition.active = true;
      }
    }
    this.lastFocusedState = isFocused;
  }

  public getSavedPose(): SavedCameraPose {
    return {
      mode: this.mode,
      position: [this.camera.position.x, this.camera.position.y, this.camera.position.z],
      target: [this.controls.target.x, this.controls.target.y, this.controls.target.z],
      yaw: this.yaw,
      pitch: this.pitch,
    };
  }

  public getOrientationAxes(): AxisProjection[] {
    this._invQuat.copy(this.camera.quaternion).invert();
    const mk = (label: "X" | "Y" | "Z", vx: number, vy: number, vz: number, color: string): AxisProjection => {
      const v = new THREE.Vector3(vx, vy, vz).applyQuaternion(this._invQuat);
      return { label, x: v.x, y: -v.y, z: v.z, color };
    };
    return [
      mk("X", 1, 0, 0, "#E57D78"),
      mk("Y", 0, 1, 0, "#71E6AE"),
      mk("Z", 0, 0, 1, "#55D9E8"),
    ].sort((a, b) => a.z - b.z);
  }

  public update(dtSec: number, simState: SimulationState, reducedMotion: boolean): void {
    const dt = Math.min(0.05, Math.max(0.001, dtSec));

    // Smooth perspective transitions
    if (this.transition.active) {
      const alpha = reducedMotion ? 1.0 : 1.0 - Math.exp(-7.5 * dt);
      this.camera.position.lerp(this.transition.goalPos, alpha);
      this.controls.target.lerp(this.transition.goalTarget, alpha);

      if (this.isLookMode()) {
        // Shortest angular interpolation for yaw
        let dYaw = this.transition.goalYaw - this.yaw;
        while (dYaw > Math.PI) dYaw -= Math.PI * 2;
        while (dYaw < -Math.PI) dYaw += Math.PI * 2;
        this.yaw += dYaw * alpha;
        this.pitch += (this.transition.goalPitch - this.pitch) * alpha;
        this._euler.set(this.pitch, this.yaw, 0, "YXZ");
        this.camera.quaternion.setFromEuler(this._euler);
      }

      if (this.camera.position.distanceTo(this.transition.goalPos) < 0.22) {
        this.camera.position.copy(this.transition.goalPos);
        this.controls.target.copy(this.transition.goalTarget);
        if (this.isLookMode()) {
          this.yaw = this.transition.goalYaw;
          this.pitch = this.transition.goalPitch;
        }
        this.transition.active = false;
      }
    } else if (this.mode === "follow" && this.prevDronePos) {
      // Carry user's chosen relative orbit offset smoothly with the selected moving drone
      const currPos = resolveFollowPosition(simState, this.settings.followEntityId);
      const dx = currPos[0] - this.prevDronePos[0];
      const dy = currPos[1] - this.prevDronePos[1];
      const dz = currPos[2] - this.prevDronePos[2];
      this.camera.position.x += dx;
      this.camera.position.y += dy;
      this.camera.position.z += dz;
      this.controls.target.x += dx;
      this.controls.target.y += dy;
      this.controls.target.z += dz;
    }
    this.prevDronePos = [...resolveFollowPosition(simState, this.settings.followEntityId)];

    // Keyboard & touch movement (WASD / Q E / Arrow look)
    this.applyKeyboardAndTouchMotion(dt);

    if (this.isLookMode()) {
      this._euler.set(this.pitch, this.yaw, 0, "YXZ");
      this.camera.quaternion.setFromEuler(this._euler);
      // Keep controls.target synced ahead of camera so switching back to Orbit is seamless
      this.camera.getWorldDirection(this._forward);
      this.controls.target.copy(this.camera.position).addScaledVector(this._forward, 26);
    } else {
      this.controls.update();
    }

    clampToBounds(this.camera.position);
    if (this.mode === "first_person") {
      this.camera.position.y = clamp(this.camera.position.y, 1.8, 38);
    }
  }

  private applyKeyboardAndTouchMotion(dt: number): void {
    const sens = this.settings.moveSensitivity;
    const boost = this.keysPressed.has("ShiftLeft") || this.keysPressed.has("ShiftRight") ? 1.85 : 1.0;

    // Arrow key camera rotation in all modes
    const rotSpeed = 1.45 * sens;
    let dYaw = 0;
    let dPitch = 0;
    if (this.keysPressed.has("ArrowLeft")) dYaw += rotSpeed * dt;
    if (this.keysPressed.has("ArrowRight")) dYaw -= rotSpeed * dt;
    if (this.keysPressed.has("ArrowUp")) dPitch += rotSpeed * dt * 0.75;
    if (this.keysPressed.has("ArrowDown")) dPitch -= rotSpeed * dt * 0.75;

    if (dYaw !== 0 || dPitch !== 0) {
      this.transition.active = false;
      if (this.isLookMode()) {
        this.yaw += dYaw;
        this.pitch = clamp(this.pitch + dPitch, -1.42, 1.42);
      } else {
        this.controls.rotateLeft(-dYaw);
        this.controls.rotateUp(-dPitch);
      }
    }

    // Directional movement input (WASD + Q/E + touch pad)
    let fwd = this.touchInput.forward;
    let right = this.touchInput.right;
    let up = this.touchInput.up;

    if (this.keysPressed.has("KeyW")) fwd += 1;
    if (this.keysPressed.has("KeyS")) fwd -= 1;
    if (this.keysPressed.has("KeyD")) right += 1;
    if (this.keysPressed.has("KeyA")) right -= 1;
    if (this.keysPressed.has("KeyE")) up += 1;
    if (this.keysPressed.has("KeyQ")) up -= 1;

    fwd = clamp(fwd, -1, 1);
    right = clamp(right, -1, 1);
    up = clamp(up, -1, 1);

    const hasInput = Math.abs(fwd) > 0.01 || Math.abs(right) > 0.01 || Math.abs(up) > 0.01;
    if (hasInput) {
      this.transition.active = false;
      if (this.mode === "first_person") {
        // Horizontal ground-plane forward/strafe in First-Person
        this._forward.set(-Math.sin(this.yaw), 0, -Math.cos(this.yaw)).normalize();
        this._right.crossVectors(this._forward, this._up).normalize();
      } else {
        this.camera.getWorldDirection(this._forward);
        if (!this.isLookMode()) {
          // Project forward onto XZ plane in Orbit/Top/Follow so WASD pans naturally
          this._forward.y = 0;
          if (this._forward.lengthSq() < 1e-4) this._forward.set(0, 0, -1);
          this._forward.normalize();
        }
        this._right.crossVectors(this._forward, this._up).normalize();
      }

      const maxSpeed = (this.mode === "first_person" ? 18 : 28) * sens * boost;
      this._moveDir
        .set(0, 0, 0)
        .addScaledVector(this._forward, fwd)
        .addScaledVector(this._right, right)
        .addScaledVector(this._up, up);
      if (this._moveDir.lengthSq() > 1) this._moveDir.normalize();
      this._moveDir.multiplyScalar(maxSpeed);

      const accel = 1.0 - Math.exp(-10 * dt);
      this.velocity.lerp(this._moveDir, accel);
    } else {
      const decel = Math.exp(-9 * dt);
      this.velocity.multiplyScalar(decel);
      if (this.velocity.lengthSq() < 1e-4) this.velocity.set(0, 0, 0);
    }

    if (this.velocity.lengthSq() > 0) {
      const delta = this.velocity.clone().multiplyScalar(dt);
      this.camera.position.add(delta);
      if (!this.isLookMode()) {
        this.controls.target.add(delta);
        clampToBounds(this.controls.target);
      }
      clampToBounds(this.camera.position);
    }
  }

  // Event handlers
  private onOrbitStart = () => {
    this.transition.active = false;
  };

  private onPointerDown = (e: PointerEvent) => {
    if (!this.isLookMode()) return;
    if (e.button === 0 || e.button === 2) {
      this.isLookDragging = true;
      this.transition.active = false;
      this.lastPointer = { x: e.clientX, y: e.clientY };
    }
  };

  private onPointerMove = (e: PointerEvent) => {
    if (!this.isLookMode()) return;
    const sens = 0.0028 * this.settings.moveSensitivity;

    if (this.pointerLocked && document.pointerLockElement === this.domElement) {
      this.transition.active = false;
      this.yaw -= e.movementX * sens;
      this.pitch = clamp(this.pitch - e.movementY * sens, -1.42, 1.42);
      return;
    }

    if (!this.isLookDragging) return;
    const dx = e.clientX - this.lastPointer.x;
    const dy = e.clientY - this.lastPointer.y;
    this.lastPointer = { x: e.clientX, y: e.clientY };
    this.yaw -= dx * sens * 1.15;
    this.pitch = clamp(this.pitch - dy * sens * 1.15, -1.42, 1.42);
  };

  private onPointerUp = () => {
    this.isLookDragging = false;
  };

  private onWheel = (e: WheelEvent) => {
    if (!this.isLookMode()) return;
    e.preventDefault();
    this.transition.active = false;
    this.camera.getWorldDirection(this._forward);
    const step = -Math.sign(e.deltaY) * 2.4 * this.settings.zoomSpeed;
    this.camera.position.addScaledVector(this._forward, step);
    clampToBounds(this.camera.position);
  };

  private onContextMenu = (e: MouseEvent) => {
    e.preventDefault();
  };

  private onPointerLockChangeEvent = () => {
    this.pointerLocked = document.pointerLockElement === this.domElement;
    this.onPointerLockChange?.(this.pointerLocked);
  };

  private onKeyDown = (e: KeyboardEvent) => {
    const tag = (e.target as HTMLElement)?.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if (
      e.code === "ArrowUp" ||
      e.code === "ArrowDown" ||
      e.code === "ArrowLeft" ||
      e.code === "ArrowRight"
    ) {
      e.preventDefault();
    }
    this.keysPressed.add(e.code);
  };

  private onKeyUp = (e: KeyboardEvent) => {
    this.keysPressed.delete(e.code);
  };

  private bindEvents(): void {
    this.controls.addEventListener("start", this.onOrbitStart);
    this.domElement.addEventListener("pointerdown", this.onPointerDown);
    window.addEventListener("pointermove", this.onPointerMove);
    window.addEventListener("pointerup", this.onPointerUp);
    this.domElement.addEventListener("wheel", this.onWheel, { passive: false });
    this.domElement.addEventListener("contextmenu", this.onContextMenu);
    document.addEventListener("pointerlockchange", this.onPointerLockChangeEvent);
    window.addEventListener("keydown", this.onKeyDown);
    window.addEventListener("keyup", this.onKeyUp);
  }

  public dispose(): void {
    this.exitPointerLock();
    this.controls.removeEventListener("start", this.onOrbitStart);
    this.domElement.removeEventListener("pointerdown", this.onPointerDown);
    window.removeEventListener("pointermove", this.onPointerMove);
    window.removeEventListener("pointerup", this.onPointerUp);
    this.domElement.removeEventListener("wheel", this.onWheel);
    this.domElement.removeEventListener("contextmenu", this.onContextMenu);
    document.removeEventListener("pointerlockchange", this.onPointerLockChangeEvent);
    window.removeEventListener("keydown", this.onKeyDown);
    window.removeEventListener("keyup", this.onKeyUp);
    this.controls.dispose();
  }
}
