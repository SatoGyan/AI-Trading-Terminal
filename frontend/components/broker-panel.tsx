"use client";

import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, CircleAlert, Loader2, RefreshCw, ShieldCheck, Unplug } from "lucide-react";

type BrokerCode = "SHOONYA" | "ZERODHA";
type BrokerRow = {
  broker: BrokerCode;
  configured: boolean;
  connected: boolean;
  session_status: "NOT_CONFIGURED" | "NOT_CONNECTED" | "ACTIVE" | "EXPIRED";
  account_id: string | null;
  broker_user_id: string | null;
  expires_at: string | null;
  selected_for_execution: boolean;
};
type BrokerStatus = {
  execution_broker: "NONE" | BrokerCode;
  trading_mode: "PAPER" | "LIVE";
  live_trading_enabled: boolean;
  brokers: BrokerRow[];
};

function formatExpiry(value: string | null) {
  if (!value) return "No active session";
  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Kolkata",
  }).format(new Date(value)) + " IST";
}

export function BrokerPanel() {
  const [status, setStatus] = useState<BrokerStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [connecting, setConnecting] = useState<BrokerCode | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetch("/api/brokers/status", { cache: "no-store" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "Could not load broker status");
      setStatus(data as BrokerStatus);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Broker status is unavailable");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const params = new URLSearchParams(window.location.search);
    const broker = params.get("broker");
    const connection = params.get("connection");
    if (broker && connection) {
      setNotice(
        connection === "connected"
          ? `${broker.toUpperCase()} login completed.`
          : `${broker.toUpperCase()} login did not complete. Check broker configuration and callback URL.`,
      );
      window.history.replaceState({}, "", window.location.pathname);
    }
  }, [refresh]);

  async function connect(broker: BrokerCode) {
    setConnecting(broker);
    setError(null);
    try {
      const response = await fetch(`/api/brokers/${broker.toLowerCase()}/login`, {
        method: "POST",
      });
      const data = await response.json();
      if (!response.ok || !data.authorization_url) {
        throw new Error(data.detail ?? "Unable to start broker login");
      }
      window.location.assign(data.authorization_url as string);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Broker login is unavailable");
      setConnecting(null);
    }
  }

  return (
    <section className="panel mt-6 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <ShieldCheck className="text-cyan-300" size={18} />
            <h3 className="font-semibold">Broker Accounts</h3>
          </div>
          <p className="muted mt-1 text-xs">
            Sessions are stored encrypted. No order execution is enabled.
          </p>
        </div>
        <button
          onClick={() => void refresh()}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-50"
        >
          <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
          Refresh
        </button>
      </div>

      {notice && (
        <p className="mt-4 rounded-lg border border-cyan-900 bg-cyan-950/30 p-3 text-sm text-cyan-200">
          {notice}
        </p>
      )}
      {error && (
        <p className="mt-4 flex items-start gap-2 rounded-lg border border-rose-900 bg-rose-950/30 p-3 text-sm text-rose-200">
          <CircleAlert size={16} className="mt-0.5 shrink-0" /> {error}
        </p>
      )}

      <div className="mt-5 grid gap-3 md:grid-cols-2">
        {(["SHOONYA", "ZERODHA"] as const).map((broker) => {
          const row = status?.brokers.find((item) => item.broker === broker);
          const connected = row?.connected ?? false;
          const configured = row?.configured ?? false;
          return (
            <article key={broker} className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <div className="flex items-center justify-between gap-2">
                <h4 className="font-medium">{broker}</h4>
                <span className={connected ? "inline-flex items-center gap-1 text-xs text-emerald-300" : "inline-flex items-center gap-1 text-xs text-slate-400"}>
                  {connected ? <CheckCircle2 size={14} /> : <Unplug size={14} />}
                  {loading ? "Checking" : row?.session_status.replaceAll("_", " ") ?? "Unknown"}
                </span>
              </div>
              <p className="muted mt-3 text-xs">
                {configured
                  ? connected
                    ? `Session expires: ${formatExpiry(row?.expires_at ?? null)}`
                    : "Credentials configured; login required."
                  : "Credentials are not configured on the backend."}
              </p>
              {row?.selected_for_execution && (
                <p className="mt-2 text-xs text-cyan-300">Selected execution broker</p>
              )}
              <button
                onClick={() => void connect(broker)}
                disabled={!configured || connecting !== null || loading}
                className="mt-4 inline-flex items-center justify-center gap-2 rounded-lg bg-cyan-400 px-3 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-300 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {connecting === broker ? <Loader2 size={14} className="animate-spin" /> : null}
                {connected ? "Re-authenticate" : "Connect Broker"}
              </button>
            </article>
          );
        })}
      </div>
      <p className="muted mt-4 text-xs">
        Current execution broker: {status?.execution_broker ?? "Loading"} · Mode: {status?.trading_mode ?? "PAPER"} · Live trading: Disabled
      </p>
    </section>
  );
}
