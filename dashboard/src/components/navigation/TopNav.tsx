import { useEffect, useRef, useState } from "react";
import { ChevronDown, Menu, Radio, Wifi, X } from "lucide-react";
import type { PrimaryRoute, WsConnectionState } from "../../types/aethersense";

interface TopNavProps {
  currentRoute: PrimaryRoute;
  onNavigate: (route: PrimaryRoute) => void;
  backendAvailable: boolean;
  healthProbed: boolean;
  wsStatus: WsConnectionState;
}

export function TopNav({
  currentRoute,
  onNavigate,
  backendAvailable,
  healthProbed,
  wsStatus,
}: TopNavProps) {
  const [drawerOpenForRoute, setDrawerOpenForRoute] = useState<PrimaryRoute | null>(null);
  const [systemsOpen, setSystemsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement | null>(null);
  const mobileOpen = drawerOpenForRoute === currentRoute;

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setSystemsOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setSystemsOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  const isSystemActive = currentRoute === "/uav" || currentRoute === "/indoor";

  const badgeTone = !healthProbed
    ? "warn"
    : !backendAvailable
      ? "err"
      : wsStatus === "RECONNECTING"
        ? "warn"
        : "ok";

  const badgeLabel = !healthProbed
    ? "CONNECTING..."
    : !backendAvailable
      ? "BACKEND DISCONNECTED"
      : wsStatus === "CONNECTED" && currentRoute === "/uav"
        ? "BACKEND CONNECTED · WS SIM STREAM"
        : wsStatus === "RECONNECTING" && currentRoute === "/uav"
          ? "WS RECONNECTING"
          : "BACKEND CONNECTED";

  const handleSelect = (route: PrimaryRoute) => {
    onNavigate(route);
    setSystemsOpen(false);
    setDrawerOpenForRoute(null);
  };

  return (
    <header className="top-nav">
      <div className="top-nav-inner">
        <button
          type="button"
          className="brand-btn"
          onClick={() => handleSelect("/")}
          aria-label="AetherSense Home"
        >
          <span className="brand-reticle" aria-hidden="true" />
          <span>AETHERSENSE</span>
        </button>

        <nav className="primary-nav-list" aria-label="Primary Navigation">
          <button
            type="button"
            className={`primary-nav-item ${currentRoute === "/" ? "active" : ""}`}
            aria-current={currentRoute === "/" ? "page" : undefined}
            onClick={() => handleSelect("/")}
          >
            Home
          </button>

          <div className="nav-dropdown-wrap" ref={dropdownRef}>
            <button
              type="button"
              className={`primary-nav-item ${isSystemActive ? "active" : ""}`}
              aria-haspopup="menu"
              aria-expanded={systemsOpen}
              onClick={() => setSystemsOpen((v) => !v)}
              style={{ display: "inline-flex", alignItems: "center", gap: 5 }}
            >
              <span>Intelligence Systems</span>
              <ChevronDown size={14} aria-hidden="true" />
            </button>

            {systemsOpen && (
              <div className="nav-dropdown-menu" role="menu" aria-label="Intelligence Systems">
                <button
                  type="button"
                  role="menuitem"
                  className={`nav-dropdown-item ${currentRoute === "/uav" ? "active" : ""}`}
                  onClick={() => handleSelect("/uav")}
                >
                  <span className="nav-dropdown-item-title">
                    <Radio size={14} color="#60a5fa" />
                    <span>UAV Intelligence</span>
                  </span>
                  <span className="nav-dropdown-item-sub">
                    Urban 28 GHz multi-UAV communication intelligence &amp; 2D Digital Twin
                  </span>
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className={`nav-dropdown-item ${currentRoute === "/indoor" ? "active" : ""}`}
                  onClick={() => handleSelect("/indoor")}
                >
                  <span className="nav-dropdown-item-title">
                    <Wifi size={14} color="#34d399" />
                    <span>Indoor Intelligence</span>
                  </span>
                  <span className="nav-dropdown-item-sub">
                    5 GHz indoor Wi-Fi CSI sensing, human tracking &amp; predictive adaptation
                  </span>
                </button>
              </div>
            )}
          </div>

          <button
            type="button"
            className={`primary-nav-item ${currentRoute === "/how-it-works" ? "active" : ""}`}
            aria-current={currentRoute === "/how-it-works" ? "page" : undefined}
            onClick={() => handleSelect("/how-it-works")}
          >
            How It Works
          </button>

          <button
            type="button"
            className={`primary-nav-item ${currentRoute === "/research" ? "active" : ""}`}
            aria-current={currentRoute === "/research" ? "page" : undefined}
            onClick={() => handleSelect("/research")}
          >
            Research &amp; Validation
          </button>

          <button
            type="button"
            className={`primary-nav-item ${currentRoute === "/about" ? "active" : ""}`}
            aria-current={currentRoute === "/about" ? "page" : undefined}
            onClick={() => handleSelect("/about")}
          >
            About AetherSense
          </button>
        </nav>

        <div className="nav-status-cluster">
          <div className={`conn-badge ${badgeTone}`} role="status" aria-live="polite">
            <span className="conn-dot" aria-hidden="true" />
            <span>{badgeLabel}</span>
          </div>
          <button
            type="button"
            className="mobile-menu-toggle"
            onClick={() => setDrawerOpenForRoute((r) => (r === currentRoute ? null : currentRoute))}
            aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={mobileOpen}
          >
            {mobileOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>
      </div>

      <div className={`mobile-nav-drawer ${mobileOpen ? "open" : ""}`}>
        <button
          type="button"
          className={`primary-nav-item ${currentRoute === "/" ? "active" : ""}`}
          onClick={() => handleSelect("/")}
          style={{ textAlign: "left" }}
        >
          Home
        </button>
        <div
          className="mono"
          style={{ fontSize: 10, color: "var(--text-muted)", padding: "4px 14px 0" }}
        >
          INTELLIGENCE SYSTEMS
        </div>
        <button
          type="button"
          className={`primary-nav-item ${currentRoute === "/uav" ? "active" : ""}`}
          onClick={() => handleSelect("/uav")}
          style={{ textAlign: "left", paddingLeft: 26 }}
        >
          UAV Intelligence (28 GHz)
        </button>
        <button
          type="button"
          className={`primary-nav-item ${currentRoute === "/indoor" ? "active" : ""}`}
          onClick={() => handleSelect("/indoor")}
          style={{ textAlign: "left", paddingLeft: 26 }}
        >
          Indoor Intelligence (5 GHz Wi-Fi CSI)
        </button>
        <button
          type="button"
          className={`primary-nav-item ${currentRoute === "/how-it-works" ? "active" : ""}`}
          onClick={() => handleSelect("/how-it-works")}
          style={{ textAlign: "left" }}
        >
          How It Works
        </button>
        <button
          type="button"
          className={`primary-nav-item ${currentRoute === "/research" ? "active" : ""}`}
          onClick={() => handleSelect("/research")}
          style={{ textAlign: "left" }}
        >
          Research &amp; Validation
        </button>
        <button
          type="button"
          className={`primary-nav-item ${currentRoute === "/about" ? "active" : ""}`}
          onClick={() => handleSelect("/about")}
          style={{ textAlign: "left" }}
        >
          About AetherSense
        </button>
      </div>
    </header>
  );
}
