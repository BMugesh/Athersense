import { useCallback, useEffect, useState } from "react";
import { Radio } from "lucide-react";
import { TopNav } from "./components/navigation/TopNav";
import { ErrorBoundary } from "./components/shared/ErrorBoundary";
import { useAetherSenseBackend } from "./hooks/useAetherSenseBackend";
import { AboutPage } from "./pages/AboutPage";
import { HomePage } from "./pages/HomePage";
import { HowItWorksPage } from "./pages/HowItWorksPage";
import { IndoorIntelligencePage } from "./pages/IndoorIntelligencePage";
import { ResearchValidationPage } from "./pages/ResearchValidationPage";
import { SimulationsPage } from "./pages/SimulationsPage";
import type { PrimaryRoute } from "./types/aethersense";

const VALID_ROUTES: PrimaryRoute[] = [
  "/",
  "/uav",
  "/indoor",
  "/how-it-works",
  "/research",
  "/about",
];

function readRouteFromHash(): PrimaryRoute {
  const raw = window.location.hash;
  if (raw && raw.startsWith("#")) {
    const clean = raw.slice(1).split("?")[0].replace(/\/+$/, "") || "/";
    if (clean === "/simulations") return "/uav";
    if (VALID_ROUTES.includes(clean as PrimaryRoute)) {
      return clean as PrimaryRoute;
    }
  }
  const pathClean = window.location.pathname.replace(/\/+$/, "") || "/";
  if (pathClean === "/simulations") return "/uav";
  return VALID_ROUTES.includes(pathClean as PrimaryRoute)
    ? (pathClean as PrimaryRoute)
    : "/";
}

export default function App() {
  const [route, setRoute] = useState<PrimaryRoute>(readRouteFromHash);

  // Only open the UAV WebSocket while actively viewing UAV Intelligence
  const backend = useAetherSenseBackend(route === "/uav");

  useEffect(() => {
    if (!window.location.hash) {
      window.history.replaceState({}, "", `#${route}`);
    }
    const sync = () => setRoute(readRouteFromHash());
    window.addEventListener("hashchange", sync);
    window.addEventListener("popstate", sync);
    return () => {
      window.removeEventListener("hashchange", sync);
      window.removeEventListener("popstate", sync);
    };
  }, [route]);

  const navigate = useCallback((next: PrimaryRoute, query?: string) => {
    const suffix = query ? `?${query}` : "";
    const targetHash = `#${next}${suffix}`;
    if (window.location.hash !== targetHash) {
      window.history.pushState({}, "", targetHash);
    }
    setRoute(next);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

  return (
    <ErrorBoundary fallbackTitle="AetherSense Application Error">
      <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
        <TopNav
          currentRoute={route}
          onNavigate={navigate}
          backendAvailable={backend.backendAvailable}
          healthProbed={backend.healthProbed}
          wsStatus={backend.wsStatus}
        />

        <div style={{ flex: "1 0 auto" }}>
          {route === "/" && (
            <HomePage
              onNavigate={navigate}
              backendAvailable={backend.backendAvailable}
              healthProbed={backend.healthProbed}
              health={backend.health}
              snapshot={backend.snapshot}
            />
          )}

          {route === "/uav" && (
            <ErrorBoundary fallbackTitle="UAV Intelligence Workspace Error">
              <div className="mode-transparency-strip">
                <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
                  <span>
                    <Radio size={12} style={{ verticalAlign: "-2px", marginRight: 5 }} />
                    UAV 28 GHZ URBAN INTELLIGENCE · SIMULATION MODE
                  </span>
                  <span className="badge badge-amber">SIMULATED RF ENVIRONMENT</span>
                  <span className="badge badge-amber">HARDWARE NOT CONNECTED</span>
                </div>
                <button
                  type="button"
                  className="btn btn-xs"
                  onClick={() => navigate("/research", "tab=uav")}
                >
                  UAV Research &amp; Benchmarks
                </button>
              </div>
              <SimulationsPage
                backendAvailable={backend.backendAvailable}
                wsStatus={backend.wsStatus}
                telemetryStale={backend.telemetryStale}
                snapshot={backend.snapshot}
                mapGeometry={backend.mapGeometry}
                scenarios={backend.scenarios}
                activeMultiScenarioId={backend.activeMultiScenarioId}
                trajectories={backend.trajectories}
                demonstrator={backend.demonstrator}
                lastError={backend.lastError}
                onClearError={backend.clearError}
                onReportError={backend.setLocalError}
                onRefreshNow={backend.refreshNow}
                onLoadDemonstrator={backend.refreshDemonstrator}
                onPatchMulti={backend.applyMultiSnapshotPatch}
                onPatchTwin={backend.applyTwinSnapshotPatch}
              />
            </ErrorBoundary>
          )}

          {route === "/indoor" && (
            <ErrorBoundary fallbackTitle="Indoor Intelligence Workspace Error">
              <IndoorIntelligencePage onNavigate={navigate} />
            </ErrorBoundary>
          )}

          {route === "/how-it-works" && (
            <HowItWorksPage
              onNavigate={navigate}
              backendAvailable={backend.backendAvailable}
              snapshot={backend.snapshot}
              demonstrator={backend.demonstrator}
              experimentsSummary={backend.experimentsSummary}
              onLoadDemonstrator={backend.refreshDemonstrator}
              onLoadExperiments={backend.refreshExperiments}
            />
          )}

          {route === "/research" && (
            <ErrorBoundary fallbackTitle="Research & Validation Error">
              <ResearchValidationPage />
            </ErrorBoundary>
          )}

          {route === "/about" && <AboutPage onNavigate={navigate} />}
        </div>

        <footer className="site-footer">
          <div className="container site-footer-inner">
            <span className="mono">
              AETHERSENSE v1.0.0 · DUAL-DOMAIN WIRELESS INTELLIGENCE RESEARCH PLATFORM
            </span>
            <span className="mono" style={{ fontSize: 11 }}>
              SIMULATION ONLY · NO PHYSICAL UAV OR WI-FI HARDWARE CONNECTED
            </span>
          </div>
        </footer>
      </div>
    </ErrorBoundary>
  );
}
