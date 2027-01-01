"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, CircleAlert, RefreshCw, Radio, Unplug } from "lucide-react";

type FeedStatus = {
  mode: "OFF" | "SIMULATED" | "LIVE";
  ready: boolean;
  simulated: boolean;
  provider: string;
  instrument_count: number;
  last_tick_at: string | null;
  connection_state: "DISCONNECTED" | "CONNECTING" | "CONNECTED" | "STREAMING" | "STALE" | "ERROR";
  broker?: "ZERODHA" | null;
  subscriptions?: number;
  subscription_mappings?: Array<{ token: number; symbol: string }>;
  task_running?: boolean;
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
  source: "SIMULATED" | "ZERODHA";
};

type Snapshot = {
  source: "SIMULATED" | "ZERODHA" | "NONE";
  simulated: boolean;
  items: Tick[];
};

type ProviderDefaultItem = {
  token: number;
  symbol: string;
  mapping?: string;
  underlying?: string;
};

const API_BASE = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8020/api").replace(/\/$/, "");

function number(value: number) {
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(value);
}

function mergeZerodhaMappings(
  existing: string,
  incoming: Array<{ token: number; symbol: string }>,
) {
  const mappings = new Map<number, string>();
  for (const row of existing.split(/[\n,]+/).map((item) => item.trim()).filter(Boolean)) {
    const separator = row.indexOf(":");
    const token = Number(row.slice(0, separator));
    const symbol = row.slice(separator + 1).trim();
    if (separator > 0 && Number.isSafeInteger(token) && token > 0 && symbol) {
      mappings.set(token, symbol);
    }
  }
  for (const item of incoming) {
    if (item.token > 0 && item.symbol) mappings.set(item.token, item.symbol);
  }
  return [...mappings.entries()]
    .sort(([left], [right]) => left - right)
    .map(([token, symbol]) => `${token}:${symbol}`)
    .join("\n");
}

export function MarketOverview() {
  const [status, setStatus] = useState<FeedStatus | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [zerodhaTokens, setZerodhaTokens] = useState("");
  const [mappingLoading, setMappingLoading] = useState(false);
  const [mappingNotice, setMappingNotice] = useState<string | null>(null);
  const [mappingReady, setMappingReady] = useState(false);
  const [mappingCoverage, setMappingCoverage] = useState("Not loaded");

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
      const feedStatus = statusData as FeedStatus;
      setStatus(feedStatus);
      setSnapshot(snapshotData as Snapshot);
      if (feedStatus.broker === "ZERODHA" && feedStatus.subscription_mappings?.length) {
        setZerodhaTokens((current) =>
          mergeZerodhaMappings(current, feedStatus.subscription_mappings ?? []),
        );
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Market data is unavailable");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadDefaultMappings = useCallback(async () => {
    setMappingLoading(true);
    try {
      const response = await fetch("/api/instruments/feed-defaults?source=ZERODHA", {
        cache: "no-store",
      });
      const body = await response.json();
      if (!response.ok) {
        throw new Error(body.detail ?? "Could not load Zerodha F&O instrument mappings");
      }
      const defaults = (body.items ?? []) as ProviderDefaultItem[];
      setMappingReady(Boolean(body.ready));
      setMappingCoverage(
        `${body.mapped_fno_count ?? 0}/${body.fno_universe_count ?? 0} F&O underlyings mapped`,
      );
      setZerodhaTokens((current) =>
        mergeZerodhaMappings(
          current,
          defaults.map((item) => ({ token: item.token, symbol: item.symbol })),
        ),
      );
      const missing = (body.missing_fno_underlyings ?? []) as string[];
      setMappingNotice(
        missing.length
          ? `${body.message ?? "Some F&O token mappings are missing."} Missing: ${missing.slice(0, 12).join(", ")}${missing.length > 12 ? "…" : ""}`
          : body.message ?? "Zerodha feed mappings loaded from the synced master.",
      );
    } catch (err) {
      setMappingReady(false);
      setMappingNotice(err instanceof Error ? err.message : "Could not load Zerodha tokens");
    } finally {
      setMappingLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    void loadDefaultMappings();
    const timer = window.setInterval(() => void refresh(), 2000);
    return () => window.clearInterval(timer);
  }, [refresh, loadDefaultMappings]);

  async function connectLiveFeed() {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      if (!zerodhaTokens.trim()) {
        throw new Error("Zerodha token list is empty. Sync the instrument master and refresh F&O tokens first.");
      }
      const tokenSymbols: Record<number, string> = {};
      for (const row of zerodhaTokens.split(/[\n,]+/).map((item) => item.trim()).filter(Boolean)) {
        const separator = row.indexOf(":");
        const token = Number(row.slice(0, separator));
        const symbol = row.slice(separator + 1).trim();
        if (separator < 1 || !Number.isSafeInteger(token) || token <= 0 || !symbol) {
          throw new Error("Invalid token mapping. Refresh defaults from the Zerodha instrument master.");
        }
        tokenSymbols[token] = symbol;
      }
      if (Object.keys(tokenSymbols).length === 0) {
        throw new Error("No Zerodha tokens found. Sync the Zerodha Instrument Master first.");
      }
      if (Object.keys(tokenSymbols).length > 3000) {
        throw new Error("Kite supports at most 3000 subscriptions per WebSocket.");
      }

      const response = await fetch(`${API_BASE}/market/connect/zerodha`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token_symbols: tokenSymbols }),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail ?? "Could not start Zerodha market feed");
      setNotice("Zerodha F&O market feed connection started. Waiting for fresh ticks.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start Zerodha market feed");
    } finally {
      setWorking(false);
    }
  }

  async function disconnectFeed() {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const response = await fetch(`${API_BASE}/market/disconnect`, { method: "POST" });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail ?? "Could not disconnect market feed");
      setNotice("Zerodha market feed disconnected.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not disconnect market feed");
    } finally {
      setWorking(false);
    }
  }

  const feedLabel = status?.simulated
    ? "SIMULATED · DEMO ONLY"
    : status?.ready
      ? "LIVE FEED · ZERODHA"
      : status?.connection_state === "CONNECTING"
        ? "CONNECTING"
        : status?.connection_state === "CONNECTED"
          ? "CONNECTED · WAITING FOR TICKS"
          : status?.connection_state === "STALE"
            ? "STALE FEED"
            : status?.connection_state === "ERROR"
              ? "FEED ERROR"
              : "FEED DISABLED";

  return (
    <section className="panel p-5 xl:col-span-2">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Activity className="text-cyan-300" size={18} />
            <h3 className="font-semibold">Market Overview</h3>
          </div>
          <p className="muted mt-1 text-xs">Zerodha live market data · NIFTY / BANKNIFTY · F&O equity universe.</p>
        </div>
        <div className="flex items-center gap-3">
          <span className={status?.simulated
            ? "rounded-full border border-amber-700/60 bg-amber-950/40 px-3 py-1 text-[11px] font-semibold text-amber-200"
            : "rounded-full border border-slate-700 px-3 py-1 text-[11px] text-slate-300"}>
            {feedLabel}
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
      {notice && <p className="mt-4 rounded-lg border border-cyan-900 bg-cyan-950/30 p-3 text-xs text-cyan-200">{notice}</p>}
      {status?.connection_state === "STALE" && (
        <p className="mt-4 rounded-lg border border-amber-900 bg-amber-950/30 p-3 text-xs text-amber-200">
          Zerodha feed is stale. Values below are the last received snapshots, not live quotes. Wait for fresh ticks before opening a PAPER position.
        </p>
      )}

      {!error && snapshot?.items.length ? (
        <div className="mt-5 grid gap-3 sm:grid-cols-2">
          {snapshot.items
            .filter((tick) => {
              const key = tick.symbol.toUpperCase().replace(/[^A-Z0-9]/g, "");
              return key === "NIFTY50" || key === "NIFTYBANK" || key.endsWith("CE") || key.endsWith("PE");
            })
            .slice(0, 8)
            .map((tick) => (
            <article key={tick.symbol} className="rounded-xl border border-slate-800 bg-slate-950/50 p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h4 className="font-semibold">{tick.display_name}</h4>
                  <p className="muted mt-1 text-[11px]">
                    {tick.source === "SIMULATED" ? "Synthetic development data · not exchange prices" : "Live market data · ZERODHA"}
                  </p>
                </div>
                <span className="rounded-md bg-slate-800 px-2 py-1 text-[10px] text-slate-300">{tick.symbol}</span>
              </div>
              {tick.last_price > 0 ? (
                <>
                  <p className="mt-4 text-2xl font-semibold tabular-nums">{number(tick.last_price)} <span className="muted text-xs font-normal">pts</span></p>
                  <p className={tick.change >= 0 ? "mt-1 text-sm text-emerald-300" : "mt-1 text-sm text-rose-300"}>
                    {tick.change >= 0 ? "+" : ""}{number(tick.change)} ({tick.change_percent.toFixed(2)}%)
                  </p>
                </>
              ) : (
                <p className="mt-4 text-sm font-medium text-amber-200">Waiting for valid LTP</p>
              )}
              <div className="muted mt-4 grid grid-cols-3 gap-2 border-t border-slate-800 pt-3 text-[11px]">
                <div><span className="block">Day High</span><strong className="mt-1 block text-slate-200">{tick.high_price > 0 ? number(tick.high_price) : "—"}</strong></div>
                <div><span className="block">Day Low</span><strong className="mt-1 block text-slate-200">{tick.low_price > 0 ? number(tick.low_price) : "—"}</strong></div>
                <div><span className="block">Volume</span><strong className="mt-1 block text-slate-200">{tick.last_price > 0 ? number(tick.volume) : "—"}</strong></div>
              </div>
            </article>
          ))}
        </div>
      ) : !error ? (
        <div className="mt-6 rounded-xl border border-dashed border-slate-700 p-8 text-center">
          <p className="font-medium text-slate-200">{loading ? "Connecting to market service..." : "Waiting for market ticks"}</p>
          <p className="muted mt-2 text-xs">
            Set MARKET_DATA_MODE=SIMULATED to preview synthetic development ticks. Real Zerodha data requires an active Kite session and the synced instrument master.
          </p>
        </div>
      ) : null}

      <div className="mt-6 rounded-xl border border-slate-800 bg-slate-950/40 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2"><Radio size={16} className="text-cyan-300" /><h4 className="text-sm font-semibold">Zerodha Market Feed</h4></div>
          <button onClick={() => void disconnectFeed()} disabled={working || status?.mode !== "LIVE"} className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 disabled:opacity-40">
            <Unplug size={13} /> Disconnect
          </button>
        </div>
        <div className="mt-4">
          <label className="text-xs text-slate-300">
            Kite index + F&O equity tokens (auto-loaded from synced master; one per line)
            <textarea
              rows={3}
              value={zerodhaTokens}
              onChange={(event) => setZerodhaTokens(event.target.value)}
              placeholder={mappingLoading ? "Loading Zerodha F&O tokens..." : "Sync Zerodha Instrument Master to load F&O universe tokens."}
              className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-200 outline-none focus:border-cyan-500"
            />
          </label>
        </div>
        <p className="muted mt-2 text-[11px]">
          {status?.subscriptions ?? 0} active subscriptions · {mappingCoverage}. The list includes NIFTY 50, NIFTY BANK and NSE cash/index tokens for current NFO option underlyings.
        </p>
        {mappingNotice && (
          <p className="mt-2 rounded-lg border border-cyan-900 bg-cyan-950/30 p-2 text-[11px] text-cyan-200">
            {mappingNotice}
          </p>
        )}
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            onClick={() => void loadDefaultMappings()}
            disabled={working || mappingLoading}
            className="inline-flex items-center justify-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 disabled:opacity-50"
          >
            {mappingLoading ? "Loading..." : "Refresh F&O Tokens"}
          </button>
          <button onClick={() => void connectLiveFeed()} disabled={working || mappingLoading || !zerodhaTokens.trim() || !mappingReady} className="inline-flex items-center justify-center gap-2 rounded-lg bg-cyan-400 px-4 py-2 text-xs font-semibold text-slate-950 disabled:opacity-50">
            {working ? "Please wait..." : mappingReady ? "Connect Zerodha Live Feed" : "Complete F&O Mapping First"}
          </button>
        </div>
      </div>

      <p className="muted mt-4 text-[11px]">
        Provider: ZERODHA · Instruments: {status?.instrument_count ?? 0} · Subscriptions: {status?.subscriptions ?? 0} · Connection: {status?.connection_state ?? "Unknown"}
        {status?.last_tick_at ? ` · Last tick: ${new Date(status.last_tick_at).toLocaleTimeString("en-IN")}` : ""}
      </p>
    </section>
  );
}
