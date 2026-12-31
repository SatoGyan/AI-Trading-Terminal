"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, CircleAlert, RefreshCw } from "lucide-react";

type FeedStatus = {
  mode: "OFF" | "SIMULATED";
  ready: boolean;
  simulated: boolean;
  provider: string;
  instrument_count: number;
  last_tick_at: string | null;
};

type Tick = {
  symbol: string;
  display_name: string;
  last_price: number;
  change: number;
  change_percent: number;
  high_price: number;
  low_price: number;
  volume: number;
  timestamp: string;
  source: "SIMULATED";
};

type Snapshot = {
  source: "SIMULATED" | "NONE";
  simulated: boolean;
  items: Tick[];
};

const API_BASE = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8020/api").replace(/\/$/, "");

function number(value: number) {
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(value);
}

export function MarketOverview() {
  const [status, setStatus] = useState<FeedStatus | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const [statusResponse, snapshotResponse] = await Promise.all([
        fetch(`${API_BASE}/market/status`, { cache: "no-store" }),
        fetch(`${API_BASE}/market/snapshot`, { cache: "no-store" }),
      ]);
      if (!statusResponse.ok || !snapshotResponse.ok) {
        throw new Error("Market data API is not available. Check that the backend is running.");
      }
      const [statusData, snapshotData] = await Promise.all([
        statusResponse.json(),
        snapshotResponse.json(),
      ]);
      setStatus(statusData as FeedStatus);
      setSnapshot(snapshotData as Snapshot);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Market data is unavailable");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 2000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  return (
    <section className="panel p-5 xl:col-span-2">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Activity className="text-cyan-300" size={18} />
            <h3 className="font-semibold">Market Overview</h3>
          </div>
          <p className="muted mt-1 text-xs">Instrument snapshots refresh every 2 seconds.</p>
        </div>
        <div className="flex items-center gap-3">
          <span className={status?.simulated
            ? "rounded-full border border-amber-700/60 bg-amber-950/40 px-3 py-1 text-[11px] font-semibold text-amber-200"
            : "rounded-full border border-slate-700 px-3 py-1 text-[11px] text-slate-300"}>
            {status?.simulated ? "SIMULATED · DEMO ONLY" : status?.ready ? "CONNECTED" : "FEED DISABLED"}
          </span>
          <button onClick={() => void refresh()} disabled={loading} aria-label="Refresh market data" className="rounded-lg border border-slate-700 p-2 text-slate-300 hover:bg-slate-800 disabled:opacity-50">
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
          </button>
        </div>
      </div>

      {error && (
        <div className="mt-4 flex items-start gap-2 rounded-lg border border-rose-900 bg-rose-950/30 p-3 text-xs text-rose-200">
          <CircleAlert size={15} className="mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {!error && snapshot?.items.length ? (
        <div className="mt-5 grid gap-3 sm:grid-cols-2">
          {snapshot.items.map((tick) => (
            <article key={tick.symbol} className="rounded-xl border border-slate-800 bg-slate-950/50 p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h4 className="font-semibold">{tick.display_name}</h4>
                  <p className="muted mt-1 text-[11px]">Synthetic development data · not exchange prices</p>
                </div>
                <span className="rounded-md bg-slate-800 px-2 py-1 text-[10px] text-slate-300">{tick.symbol}</span>
              </div>
              <p className="mt-4 text-2xl font-semibold tabular-nums">{number(tick.last_price)} <span className="muted text-xs font-normal">pts</span></p>
              <p className={tick.change >= 0 ? "mt-1 text-sm text-emerald-300" : "mt-1 text-sm text-rose-300"}>
                {tick.change >= 0 ? "+" : ""}{number(tick.change)} ({tick.change_percent.toFixed(2)}%)
              </p>
              <div className="muted mt-4 grid grid-cols-3 gap-2 border-t border-slate-800 pt-3 text-[11px]">
                <div><span className="block">Day High</span><strong className="mt-1 block text-slate-200">{number(tick.high_price)}</strong></div>
                <div><span className="block">Day Low</span><strong className="mt-1 block text-slate-200">{number(tick.low_price)}</strong></div>
                <div><span className="block">Volume</span><strong className="mt-1 block text-slate-200">{number(tick.volume)}</strong></div>
              </div>
            </article>
          ))}
        </div>
      ) : !error ? (
        <div className="mt-6 rounded-xl border border-dashed border-slate-700 p-8 text-center">
          <p className="font-medium text-slate-200">{loading ? "Connecting to local market service..." : "Market feed is disabled"}</p>
          <p className="muted mt-2 text-xs">
            Set MARKET_DATA_MODE=SIMULATED in backend/.env to preview the dashboard with clearly labeled synthetic ticks.
          </p>
        </div>
      ) : null}

      <p className="muted mt-4 text-[11px]">
        Provider: {status?.provider ?? "Unknown"} · Instruments: {status?.instrument_count ?? 0}
        {status?.last_tick_at ? ` · Last tick: ${new Date(status.last_tick_at).toLocaleTimeString("en-IN")}` : ""}
      </p>
    </section>
  );
}
