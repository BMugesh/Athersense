import React, { Component, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Header, type AppRoute } from "./components/layout/Header";
import { OverviewPage } from "./pages/OverviewPage";
import { SimulationsPage } from "./pages/SimulationsPage";
import { HowItWorksPage } from "./pages/HowItWorksPage";
import { NetworkIntelligencePage } from "./pages/NetworkIntelligencePage";
import { AboutPage } from "./pages/AboutPage";
import { ResearchPage } from "./pages/ResearchPage";
import { TechnologyPage } from "./pages/TechnologyPage";
import { stepDemoSimulation } from "./simulation/simulationEngine";
import {
  adaptBackendSnapshot,
  fetchBackendSnapshot,
  probeBackendHealth,
  stepTwinSession,
  subscribeBackendTelemetry,
  type BackendHealth,
} from "./api/backendAdapter";
import type {
  CameraMode,
  ConceptId,
  OrchestrationDecisionItem,
  SavedCameraPose,
  SimulationConfig,
  SimulationState,
  Vec3,
} from "./simulation/types";

class StageErrorBoundary extends Component<
  { children: React.ReactNode },
  { hasError: boolean }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  render() {
    if (this.state.hasError) {
      return (
        <div
          className="sim-viewport"
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            padding: 24,
            color: "#9aa8b4",
            fontFamily: "var(--font-mono)",
            fontSize: 12,
          }}
        >
          Simulation renderer encountered an error. Switch to 2D view or reload.
        </div>
      );
    }
    return this.props.children;
  }
}

const VALID_ROUTES: AppRoute[] = [
  "/",
  "/simulations",
  "/how-it-works",
  "/network-intelligence",
  "/digital-twin",
  "/about",
  "/research",
  "/technology",
];

function parseLocation(): { route: AppRoute; mode: "demo" | "backend" | null } {
  const rawHash = window.location.hash;
  if (rawHash && rawHash.startsWith("#")) {
    const withoutHash = rawHash.slice(1);
    const [pathPart, queryPart] = withoutHash.split("?");
    const cleanPath = (pathPart || "/").replace(/\/+$/, "") || "/";
    const route = VALID_ROUTES.includes(cleanPath as AppRoute)
      ? (cleanPath as AppRoute)
      : "/";
    const params = new URLSearchParams(queryPart || "");
    const m = params.get("mode");
    const mode = m === "demo" || m === "backend" ? m : null;
    return { route, mode };
  }
  const clean = window.location.pathname.replace(/\/+$/, "") || "/";
  const route = VALID_ROUTES.includes(clean as AppRoute) ? (clean as AppRoute) : "/";
  return { route, mode: null };
}

function buildHash(route: AppRoute, mode: "demo" | "backend" | null): string {
  if (route === "/simulations" && mode) {
    return `#/simulations?mode=${mode}`;
  }
  return `#${route}`;
}

const DEFAULT_CONFIG: SimulationConfig = {
  playing: true,
  speed: 1,
  viewMode: "3d",
  camera: {
    mode: "orbit",
    moveSensitivity: 1.0,
    zoomSpeed: 1.0,
    resetNonce: 0,
  },
  showSignalPaths: true,
  showObstacles: true,
  enableSecondReceiver: true,
  showTrajectory: true,
  selectedConcept: "direct",
  storyStep: null,
  dataSource: "backend",
  particleTier: "full",
};

export default function App() {
  const initialLoc = parseLocation();
  const [route, setRoute] = useState<AppRoute>(initialLoc.route);
  const [modeChosen, setModeChosen] = useState<"demo" | "backend" | null>(() => {
    if (initialLoc.route === "/digital-twin") return "backend";
    return initialLoc.mode;
  });

  const [config, setConfig] = useState<SimulationConfig>(() => ({
    ...DEFAULT_CONFIG,
    dataSource:
      initialLoc.mode === "demo" ? "demo" : "backend",
  }));

  const [reducedMotion, setReducedMotion] = useState(
    () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false
  );
  const [backendHealth, setBackendHealth] = useState<BackendHealth>({
    available: false,
    datasetLoaded: false,
    modelsLoaded: false,
  });
  const [backendProbed, setBackendProbed] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);

  const wsConnectedRef = useRef(false);
  const lastSeqRef = useRef<number>(0);
  const bootEpochRef = useRef<string>("");
  const mapGeometryRef = useRef<Record<string, unknown> | undefined>(undefined);
  const recentDecisionsRef = useRef<OrchestrationDecisionItem[]>([]);

  const simTimeRef = useRef(1.2);
  const stepCountRef = useRef(0);
  const trailRef = useRef<Vec3[]>([]);
  const fusedTrailRef = useRef<Vec3[]>([]);
  const savedCameraPoseRef = useRef<SavedCameraPose | null>(null);

  const [simState, setSimState] = useState<SimulationState>(() =>
    stepDemoSimulation(simTimeRef.current, DEFAULT_CONFIG, [], [], 0)
  );

  const configRef = useRef(config);
  configRef.current = config;

  // Sync route + hash/popstate listeners + backend probe
  useEffect(() => {
    if (!window.location.hash) {
      const targetHash = buildHash(initialLoc.route, initialLoc.route === "/digital-twin" ? "backend" : initialLoc.mode);
      window.history.replaceState({}, "", targetHash);
    }

    const syncFromUrl = () => {
      const parsed = parseLocation();
      setRoute(parsed.route);
      if (parsed.route === "/digital-twin") {
        setModeChosen("backend");
        setConfig((c) => ({ ...c, dataSource: "backend", enableSecondReceiver: true }));
      } else if (parsed.route === "/simulations") {
        setModeChosen(parsed.mode);
        if (parsed.mode) {
          setConfig((c) => ({
            ...c,
            dataSource: parsed.mode!,
            enableSecondReceiver: true,
          }));
        }
      }
    };

    window.addEventListener("hashchange", syncFromUrl);
    window.addEventListener("popstate", syncFromUrl);

    const mq = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    const onMq = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
    mq?.addEventListener?.("change", onMq);

    probeBackendHealth().then((health) => {
      setBackendHealth(health);
      setBackendProbed(true);
    });

    const healthTimer = window.setInterval(() => {
      probeBackendHealth().then((health) => {
        setBackendHealth(health);
        setBackendProbed(true);
      });
    }, 8000);

    return () => {
      window.removeEventListener("hashchange", syncFromUrl);
      window.removeEventListener("popstate", syncFromUrl);
      mq?.removeEventListener?.("change", onMq);
      window.clearInterval(healthTimer);
    };
  }, []);

  const navigate = useCallback((nextRoute: AppRoute) => {
    const nextMode = nextRoute === "/digital-twin" ? "backend" : modeChosen;
    const nextHash = buildHash(nextRoute, nextMode);
    if (window.location.hash !== nextHash) {
      window.history.pushState({}, "", nextHash);
    }
    setRoute(nextRoute);
    if (nextRoute === "/digital-twin") {
      setModeChosen("backend");
      setConfig((c) => ({ ...c, dataSource: "backend", enableSecondReceiver: true }));
    }
    window.scrollTo({ top: 0, behavior: reducedMotion ? "auto" : "smooth" });
  }, [modeChosen, reducedMotion]);

  const handleSelectMode = useCallback((mode: "demo" | "backend" | null) => {
    setModeChosen(mode);
    const nextHash = buildHash("/simulations", mode);
    if (window.location.hash !== nextHash) {
      window.history.pushState({}, "", nextHash);
    }
    if (mode === "demo") {
      setConfig((c) => ({
        ...c,
        dataSource: "demo",
        playing: true,
        enableSecondReceiver: true,
      }));
      const next = stepDemoSimulation(
        simTimeRef.current,
        { ...configRef.current, dataSource: "demo", playing: true, enableSecondReceiver: true },
        trailRef.current,
        fusedTrailRef.current,
        stepCountRef.current
      );
      setSimState(next);
    } else if (mode === "backend") {
      setConfig((c) => ({
        ...c,
        dataSource: "backend",
        enableSecondReceiver: true,
      }));
    }
  }, []);

  const handleLaunchDemo = useCallback(() => {
    setModeChosen("demo");
    const nextHash = buildHash("/simulations", "demo");
    if (window.location.hash !== nextHash) {
      window.history.pushState({}, "", nextHash);
    }
    setRoute("/simulations");
    setConfig((c) => ({
      ...c,
      dataSource: "demo",
      playing: true,
      enableSecondReceiver: true,
    }));
    window.scrollTo({ top: 0, behavior: reducedMotion ? "auto" : "smooth" });
  }, [reducedMotion]);

  const handleLaunchBackend = useCallback(() => {
    setModeChosen("backend");
    const nextHash = buildHash("/simulations", "backend");
    if (window.location.hash !== nextHash) {
      window.history.pushState({}, "", nextHash);
    }
    setRoute("/simulations");
    setConfig((c) => ({
      ...c,
      dataSource: "backend",
      enableSecondReceiver: true,
    }));
    window.scrollTo({ top: 0, behavior: reducedMotion ? "auto" : "smooth" });
  }, [reducedMotion]);

  // Demo Mode animation loop (~30 FPS in browser TypeScript engine)
  useEffect(() => {
    if (config.dataSource !== "demo") return;
    if (route !== "/simulations" && route !== "/digital-twin") return;

    let rafId = 0;
    let lastTs = performance.now();
    let lastReactPush = 0;

    const tick = (now: number) => {
      rafId = requestAnimationFrame(tick);
      const dtWall = Math.min(0.08, (now - lastTs) / 1000);
      lastTs = now;

      const cfg = configRef.current;
      if (cfg.playing) {
        const motionFactor = reducedMotion ? 0.35 : 1.0;
        simTimeRef.current += dtWall * cfg.speed * motionFactor;
        stepCountRef.current += 1;
      }

      if (now - lastReactPush >= 32) {
        lastReactPush = now;
        const next = stepDemoSimulation(
          simTimeRef.current,
          cfg,
          trailRef.current,
          fusedTrailRef.current,
          stepCountRef.current
        );
        trailRef.current = next.drone.trail;
        fusedTrailRef.current = next.fusedEstimate.trail;
        setSimState(next);
      }
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [route, config.dataSource, reducedMotion]);

  // Immediate Demo recompute when toggles change while paused
  useEffect(() => {
    if (config.dataSource !== "demo") return;
    const next = stepDemoSimulation(
      simTimeRef.current,
      config,
      trailRef.current,
      fusedTrailRef.current,
      stepCountRef.current
    );
    setSimState(next);
  }, [
    config.showObstacles,
    config.enableSecondReceiver,
    config.showSignalPaths,
    config.showTrajectory,
    config.dataSource,
  ]);

  const pullBackendNow = useCallback(async () => {
    const res = await fetchBackendSnapshot(!mapGeometryRef.current);
    if (res) {
      setBackendHealth((prev) => ({ ...prev, available: true }));
      setBackendProbed(true);
      if (res.mapGeometry) mapGeometryRef.current = res.mapGeometry;
      if (res.decisions) recentDecisionsRef.current = res.decisions;
      const seq = Number((res.snapshot as Record<string, unknown>)?.sequence_id ?? 0);
      if (seq > 0) lastSeqRef.current = Math.max(lastSeqRef.current, seq);
      setSimState(
        adaptBackendSnapshot(
          res.snapshot,
          mapGeometryRef.current,
          configRef.current,
          recentDecisionsRef.current,
          wsConnectedRef.current
        )
      );
    }
  }, []);

  // Backend Sync: single persistent WebSocket /ws/telemetry + REST snapshot fallback
  useEffect(() => {
    if (config.dataSource !== "backend") {
      wsConnectedRef.current = false;
      setWsConnected(false);
      lastSeqRef.current = 0;
      return;
    }
    let active = true;

    const pull = async () => {
      const res = await fetchBackendSnapshot(!mapGeometryRef.current);
      if (active && res) {
        setBackendHealth((prev) => ({ ...prev, available: true }));
        setBackendProbed(true);
        if (res.mapGeometry) mapGeometryRef.current = res.mapGeometry;
        if (res.decisions) recentDecisionsRef.current = res.decisions;
        const seq = Number((res.snapshot as Record<string, unknown>)?.sequence_id ?? 0);
        if (seq > 0) lastSeqRef.current = Math.max(lastSeqRef.current, seq);
        setSimState(
          adaptBackendSnapshot(
            res.snapshot,
            mapGeometryRef.current,
            configRef.current,
            recentDecisionsRef.current,
            wsConnectedRef.current
          )
        );
      }
    };
    pull();

    const unsubWs = subscribeBackendTelemetry(
      (snap) => {
        if (!active) return;
        setBackendHealth((prev) => (prev.available ? prev : { ...prev, available: true }));
        const epoch = String(snap?.boot_epoch ?? "");
        if (epoch && epoch !== bootEpochRef.current) {
          bootEpochRef.current = epoch;
          lastSeqRef.current = 0;
        }
        const seq = Number(snap?.sequence_id ?? 0);
        if (seq > 0 && seq <= lastSeqRef.current) return;
        if (seq > 0) lastSeqRef.current = seq;
        const latest = snap?.orchestration?.latest_decision;
        if (latest && !recentDecisionsRef.current.some((d) => d.decision_id === latest.decision_id)) {
          recentDecisionsRef.current = [...recentDecisionsRef.current, latest].slice(-20);
        }
        setSimState(
          adaptBackendSnapshot(
            snap,
            mapGeometryRef.current,
            configRef.current,
            recentDecisionsRef.current,
            true
          )
        );
      },
      (connected) => {
        if (active) {
          wsConnectedRef.current = connected;
          setWsConnected(connected);
          if (!connected) {
            setSimState((prev) => ({
              ...prev,
              telemetry: { ...prev.telemetry, stale: true },
            }));
          }
        }
      }
    );

    const timer = window.setInterval(() => {
      if (!active || wsConnectedRef.current) return;
      pull();
    }, 2500);

    return () => {
      active = false;
      unsubWs();
      window.clearInterval(timer);
    };
  }, [config.dataSource]);

  // Keyboard shortcuts when viewing simulations or digital twin
  useEffect(() => {
    if (route !== "/simulations" && route !== "/digital-twin") return;
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.code === "Space" && configRef.current.dataSource === "demo") {
        e.preventDefault();
        setConfig((c) => ({ ...c, playing: !c.playing }));
      } else if ((e.key === "v" || e.key === "V")) {
        setConfig((c) => ({ ...c, viewMode: c.viewMode === "3d" ? "2d" : "3d" }));
      } else if (e.key === "c" || e.key === "C") {
        const order: CameraMode[] = [
          "orbit",
          "first_person",
          "free",
          "top",
          "side",
          "follow",
          "gnb_follow",
        ];
        setConfig((c) => {
          const next = order[(order.indexOf(c.camera.mode) + 1) % order.length];
          return {
            ...c,
            viewMode: "3d",
            camera: { ...c.camera, mode: next },
          };
        });
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [route]);

  const handleSelectConcept = useCallback((concept: ConceptId) => {
    setConfig((c) => ({
      ...c,
      selectedConcept: concept,
      enableSecondReceiver: concept === "fusion" ? true : c.enableSecondReceiver,
    }));
  }, []);

  const handleResetDemo = useCallback(() => {
    simTimeRef.current = 1.2;
    stepCountRef.current = 0;
    trailRef.current = [];
    fusedTrailRef.current = [];
    setSimState(stepDemoSimulation(1.2, configRef.current, [], [], 0));
  }, []);

  const handleAdvanceDemo = useCallback(() => {
    simTimeRef.current += 0.5;
    stepCountRef.current += 1;
    const next = stepDemoSimulation(
      simTimeRef.current,
      configRef.current,
      trailRef.current,
      fusedTrailRef.current,
      stepCountRef.current
    );
    trailRef.current = next.drone.trail;
    fusedTrailRef.current = next.fusedEstimate.trail;
    setSimState(next);
  }, []);

  const handleCycleSpeed = useCallback(() => {
    const speeds: Array<0.5 | 1 | 2> = [0.5, 1, 2];
    setConfig((c) => {
      const next = speeds[(speeds.indexOf(c.speed) + 1) % speeds.length] ?? 1;
      return { ...c, speed: next };
    });
  }, []);

  const handleForce2DFallback = useCallback(() => {
    setConfig((c) => ({ ...c, viewMode: "2d" }));
  }, []);

  const handleResetCamera = useCallback(() => {
    savedCameraPoseRef.current = null;
    setConfig((c) => ({
      ...c,
      camera: { ...c.camera, resetNonce: c.camera.resetNonce + 1 },
    }));
  }, []);

  const handleUpdateConfig = useCallback((patch: Partial<SimulationConfig>) => {
    setConfig((c) => ({ ...c, ...patch }));
  }, []);

  const handleFollowTarget = useCallback((mode: CameraMode, targetId: string) => {
    setConfig((c) => ({
      ...c,
      viewMode: "3d",
      camera: {
        ...c.camera,
        mode,
        followEntityId: mode === "follow" ? targetId : c.camera.followEntityId,
        followGnbId: mode === "gnb_follow" ? targetId : c.camera.followGnbId,
      },
    }));
  }, []);

  const handleStepBackendTwin = useCallback(async () => {
    await stepTwinSession(0.25);
    await pullBackendNow();
  }, [pullBackendNow]);

  const headerStatus = useMemo<{
    text: string;
    tone: "demo" | "connected" | "running" | "warn" | "error";
  }>(() => {
    if (config.dataSource === "demo" && (modeChosen === "demo" || route === "/simulations")) {
      return config.playing
        ? { text: "DEMO SIMULATION", tone: "demo" }
        : { text: "SIMULATION PAUSED", tone: "warn" };
    }
    if (!backendHealth.available) {
      if (!backendProbed) {
        return { text: "CONNECTING TO BACKEND...", tone: "warn" };
      }
      return { text: "BACKEND DISCONNECTED", tone: "error" };
    }
    if (simState.telemetry.stale) {
      return { text: "DATA STALE", tone: "warn" };
    }
    if (simState.simulationControl?.running) {
      return { text: "BACKEND SIMULATION RUNNING", tone: "running" };
    }
    return { text: "BACKEND CONNECTED · PAUSED", tone: "connected" };
  }, [
    config.dataSource,
    config.playing,
    modeChosen,
    route,
    backendHealth.available,
    backendProbed,
    simState.telemetry.stale,
    simState.simulationControl?.running,
  ]);

  const displayedSimState = useMemo(() => {
    if (config.dataSource === "backend" && simState.telemetry.sourceLabel !== "BACKEND SIMULATED") {
      return { ...simState, buildings: [], signalPaths: [] };
    }
    return simState;
  }, [config.dataSource, simState]);

  return (
    <>
      <Header
        currentRoute={route}
        onNavigate={navigate}
        statusText={headerStatus.text}
        statusTone={headerStatus.tone}
      />

      {route === "/" && (
        <OverviewPage
          onNavigate={navigate}
          onLaunchDemo={handleLaunchDemo}
          onLaunchBackend={handleLaunchBackend}
          backendAvailable={backendHealth.available}
        />
      )}

      {(route === "/simulations" || route === "/digital-twin") && (
        <StageErrorBoundary>
          <SimulationsPage
            modeChosen={route === "/digital-twin" ? "backend" : modeChosen}
            simState={displayedSimState}
            config={config}
            reducedMotion={reducedMotion}
            backendAvailable={backendHealth.available}
            wsConnected={wsConnected}
            savedCameraPoseRef={savedCameraPoseRef}
            onSelectMode={handleSelectMode}
            onSelectConcept={handleSelectConcept}
            onResetCamera={handleResetCamera}
            onForce2DFallback={handleForce2DFallback}
            onToggleDemoPlay={() => setConfig((c) => ({ ...c, playing: !c.playing }))}
            onResetDemo={handleResetDemo}
            onAdvanceDemo={handleAdvanceDemo}
            onCycleSpeed={handleCycleSpeed}
            onUpdateConfig={handleUpdateConfig}
            onRefreshBackend={pullBackendNow}
            onFollowTarget={handleFollowTarget}
          />
        </StageErrorBoundary>
      )}

      {route === "/how-it-works" && (
        <HowItWorksPage
          simState={simState}
          config={config}
          backendAvailable={backendHealth.available}
          onNavigate={navigate}
          onStepBackendTwin={handleStepBackendTwin}
        />
      )}

      {route === "/network-intelligence" && (
        <NetworkIntelligencePage
          simState={simState}
          config={config}
          backendAvailable={backendHealth.available}
          onNavigate={navigate}
          onOpenDigitalTwin={() => navigate("/digital-twin")}
        />
      )}

      {route === "/about" && <AboutPage onNavigate={navigate} />}
      {route === "/research" && <ResearchPage onNavigate={navigate} />}
      {route === "/technology" && <TechnologyPage onNavigate={navigate} />}
    </>
  );
}
