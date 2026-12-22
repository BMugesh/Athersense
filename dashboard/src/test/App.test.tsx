import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, within } from "@testing-library/react";
import App from "../App";

beforeEach(() => {
  HTMLCanvasElement.prototype.getContext = vi.fn(() => ({
    save: vi.fn(),
    restore: vi.fn(),
    scale: vi.fn(),
    fillRect: vi.fn(),
    strokeRect: vi.fn(),
    clearRect: vi.fn(),
    beginPath: vi.fn(),
    closePath: vi.fn(),
    moveTo: vi.fn(),
    lineTo: vi.fn(),
    arc: vi.fn(),
    fill: vi.fn(),
    stroke: vi.fn(),
    fillText: vi.fn(),
    translate: vi.fn(),
    rotate: vi.fn(),
    setLineDash: vi.fn(),
  })) as unknown as typeof HTMLCanvasElement.prototype.getContext;

  window.scrollTo = vi.fn();
  window.location.hash = "#/";

  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.reject(new Error("Connection refused")))
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("AetherSense Unified Dual-Domain Platform", () => {
  it("renders unified global navigation, dual-domain entry points, and disconnected state", async () => {
    render(<App />);

    const nav = screen.getByRole("navigation", { name: "Primary Navigation" });
    expect(within(nav).getByRole("button", { name: "Home" })).toBeInTheDocument();
    expect(within(nav).getByRole("button", { name: "Intelligence Systems" })).toBeInTheDocument();
    expect(within(nav).getByRole("button", { name: "How It Works" })).toBeInTheDocument();
    expect(within(nav).getByRole("button", { name: "Research & Validation" })).toBeInTheDocument();
    expect(within(nav).getByRole("button", { name: "About AetherSense" })).toBeInTheDocument();

    expect(
      screen.getByRole("heading", {
        name: "AetherSense — Predictive, Environment-Aware Wireless Intelligence",
      })
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "UAV Intelligence" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Indoor Intelligence" })).toBeInTheDocument();

    const discBadges = await screen.findAllByText("BACKEND DISCONNECTED");
    expect(discBadges.length).toBeGreaterThanOrEqual(1);
  });

  it("navigates across Intelligence Systems dropdown, How It Works, Research, and About", async () => {
    render(<App />);

    const nav = screen.getByRole("navigation", { name: "Primary Navigation" });
    fireEvent.click(within(nav).getByRole("button", { name: "Intelligence Systems" }));
    const menu = screen.getByRole("menu", { name: "Intelligence Systems" });
    fireEvent.click(within(menu).getByRole("menuitem", { name: /UAV Intelligence/ }));
    expect(screen.getByText("2D DIGITAL TWIN WORKSPACE")).toBeInTheDocument();
    expect(screen.getByLabelText("2D Network Simulation Viewport")).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole("button", { name: "Intelligence Systems" }));
    const menu2 = screen.getByRole("menu", { name: "Intelligence Systems" });
    fireEvent.click(within(menu2).getByRole("menuitem", { name: /Indoor Intelligence/ }));
    expect(await screen.findByText(/Indoor Wi-Fi Backend Unavailable/i)).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole("button", { name: "How It Works" }));
    expect(screen.getByRole("heading", { name: "How It Works" })).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole("button", { name: "Research & Validation" }));
    expect(screen.getByRole("heading", { name: "Research & Validation" })).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole("button", { name: "About AetherSense" }));
    expect(screen.getByRole("heading", { name: "About AetherSense" })).toBeInTheDocument();
  });

  it("redirects legacy #/simulations hash cleanly to UAV Intelligence", () => {
    window.location.hash = "#/simulations";
    render(<App />);
    expect(screen.getByText("2D DIGITAL TWIN WORKSPACE")).toBeInTheDocument();
  });
});
