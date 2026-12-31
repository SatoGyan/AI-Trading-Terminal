export type ServiceState = "NOT_CONFIGURED" | "UNKNOWN" | "READY" | "DEGRADED";

export interface HealthResponse { status: string; service: string; }

export interface SystemStatus {
  status: "ready" | "degraded";
  trading_mode: "PAPER" | "LIVE";
  live_trading_enabled: boolean;
  execution_broker: "NONE" | "SHOONYA" | "ZERODHA";
  checks: { database: string; redis: string };
}
