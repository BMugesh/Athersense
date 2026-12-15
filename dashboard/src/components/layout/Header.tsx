import React, { useState } from "react";
import { Menu, X } from "lucide-react";

export type AppRoute =
  | "/"
  | "/simulations"
  | "/how-it-works"
  | "/network-intelligence"
  | "/digital-twin"
  | "/about"
  | "/research"
  | "/technology";

interface HeaderProps {
  currentRoute: AppRoute;
  onNavigate: (route: AppRoute) => void;
  statusText: string;
  statusTone: "demo" | "connected" | "running" | "warn" | "error";
}

const NAV_ITEMS: Array<{ label: string; route: AppRoute }> = [
  { label: "Overview", route: "/" },
  { label: "Simulations", route: "/simulations" },
  { label: "How AetherSense Works", route: "/how-it-works" },
  { label: "Network Intelligence", route: "/network-intelligence" },
  { label: "Digital Twin", route: "/digital-twin" },
  { label: "About", route: "/about" },
];

export const Header: React.FC<HeaderProps> = ({
  currentRoute,
  onNavigate,
  statusText,
  statusTone,
}) => {
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLinkClick = (e: React.MouseEvent, route: AppRoute) => {
    e.preventDefault();
    setMobileOpen(false);
    onNavigate(route);
  };

  return (
    <header className="site-header">
      <div className="header-inner">
        <a
          href="#/"
          className="brand-link"
          onClick={(e) => handleLinkClick(e, "/")}
          aria-label="AetherSense Home"
        >
          <span className="brand-mark" aria-hidden="true" />
          <span className="brand-wordmark">AetherSense</span>
        </a>

        <nav className="nav-links" aria-label="Primary Navigation">
          {NAV_ITEMS.map((item) => (
            <a
              key={item.route}
              href={`#${item.route === "/" ? "" : item.route}`}
              className={`nav-link ${currentRoute === item.route ? "active" : ""}`}
              onClick={(e) => handleLinkClick(e, item.route)}
            >
              {item.label}
            </a>
          ))}
        </nav>

        <div className="header-actions">
          <span className={`status-pill tone-${statusTone}`} title="Current verification status">
            <span className="status-dot" />
            <span>{statusText}</span>
          </span>

          <button
            type="button"
            className="mobile-menu-btn"
            aria-label={mobileOpen ? "Close menu" : "Open menu"}
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen((prev) => !prev)}
          >
            {mobileOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="mobile-drawer" role="dialog" aria-label="Mobile menu">
          {NAV_ITEMS.map((item) => (
            <a
              key={item.route}
              href={`#${item.route === "/" ? "" : item.route}`}
              className={`nav-link ${currentRoute === item.route ? "active" : ""}`}
              onClick={(e) => handleLinkClick(e, item.route)}
            >
              {item.label}
            </a>
          ))}
        </div>
      )}
    </header>
  );
};
