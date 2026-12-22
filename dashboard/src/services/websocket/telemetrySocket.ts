import type { FullSnapshotResponse, WsConnectionState } from "../../types/aethersense";

export interface TelemetrySocketCallbacks {
  onSnapshot: (snapshot: FullSnapshotResponse) => void;
  onStatusChange: (status: WsConnectionState) => void;
  onError?: (reason: string) => void;
}

export class TelemetrySocketClient {
  private ws: WebSocket | null = null;
  private closed = false;
  private retryMs = 800;
  private retryTimer: number | null = null;
  private lastBootEpoch = "";
  private lastSequenceId = 0;
  private readonly callbacks: TelemetrySocketCallbacks;

  constructor(callbacks: TelemetrySocketCallbacks) {
    this.callbacks = callbacks;
  }

  connect(): void {
    this.closed = false;
    this.openSocket(false);
  }

  disconnect(): void {
    this.closed = true;
    if (this.retryTimer !== null) {
      window.clearTimeout(this.retryTimer);
      this.retryTimer = null;
    }
    if (this.ws) {
      this.ws.onopen = null;
      this.ws.onmessage = null;
      this.ws.onclose = null;
      this.ws.onerror = null;
      try {
        this.ws.close();
      } catch {
        // Ignore close errors during teardown
      }
      this.ws = null;
    }
    this.callbacks.onStatusChange("DISCONNECTED");
  }

  private openSocket(isReconnect: boolean): void {
    if (this.closed) return;
    this.callbacks.onStatusChange(isReconnect ? "RECONNECTING" : "CONNECTING");

    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const url = `${proto}://${window.location.host}/ws/telemetry?mode=full`;

    try {
      this.ws = new WebSocket(url);
    } catch (err) {
      this.callbacks.onError?.(err instanceof Error ? err.message : "WebSocket construction failed");
      this.scheduleReconnect();
      return;
    }

    this.ws.onopen = () => {
      if (this.closed) return;
      this.retryMs = 800;
      this.callbacks.onStatusChange("CONNECTED");
    };

    this.ws.onmessage = (event) => {
      if (this.closed) return;
      try {
        const parsed = JSON.parse(String(event.data)) as FullSnapshotResponse;
        const epoch = String(parsed.boot_epoch ?? "");
        if (epoch && epoch !== this.lastBootEpoch) {
          this.lastBootEpoch = epoch;
          this.lastSequenceId = 0;
        }
        const seq = Number(parsed.sequence_id ?? 0);
        if (seq > 0 && seq <= this.lastSequenceId) {
          return; // Duplicate or out-of-order protection
        }
        if (seq > 0) {
          this.lastSequenceId = seq;
        }
        this.callbacks.onSnapshot(parsed);
      } catch {
        this.callbacks.onError?.("Received malformed telemetry JSON frame.");
      }
    };

    this.ws.onerror = () => {
      if (this.closed) return;
      this.callbacks.onError?.("WebSocket telemetry stream encountered a transport error.");
      try {
        this.ws?.close();
      } catch {
        // Ignore
      }
    };

    this.ws.onclose = () => {
      if (this.closed) return;
      this.scheduleReconnect();
    };
  }

  private scheduleReconnect(): void {
    if (this.closed) return;
    this.callbacks.onStatusChange("RECONNECTING");
    if (this.retryTimer !== null) {
      window.clearTimeout(this.retryTimer);
    }
    this.retryTimer = window.setTimeout(() => {
      this.openSocket(true);
    }, this.retryMs);
    this.retryMs = Math.min(8000, Math.round(this.retryMs * 1.6));
  }
}
