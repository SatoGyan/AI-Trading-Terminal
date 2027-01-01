"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Activity, CircleAlert, RefreshCw, Radio, Unplug } from "lucide-react";

type Broker = "shoonya" | "zerodha";
type FeedStatus = {
  mode: "OFF" | "SIMULATED" | "LIVE";
  ready: boolean;
  simulated: boolean;
  provider: string;
  instrument_count: number;
  last_tick_at: string | null;
  connection_state: "DISCONNECTED" | "CONNECTING" | "CONNECTED" | "STREAMING" | "STALE" | "ERROR";
  broker?: string | null;
  subscriptions?: number;
  subscription_mappings?: Array<{ token: number; symbol: string }>;
  shoonya_subscriptions?: string[];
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
  source: "SIMULATED" | "SHOONYA" | "ZERODHA";
};

type Snapshot = {
  source: "SIMULATED" | "SHOONYA" | "ZERODHA" | "NONE";
  simulated: boolean;
  items: Tick[];
};

type ProviderDefaultItem = {
  token: number;
  symbol: string;
  mapping?: string;
  subscription?: string;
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
  for (const row of existing.split(/[\\n,]+/).map((item) => item.trim()).filter(Boolean)) {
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
    .join("\\n");
}

export function MarketOverview() {
  const [status, setStatus] = useState<FeedStatus | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [broker, setBroker] = useState<Broker>("shoonya");
  const [shoonyaSubscriptions, setShoonyaSubscriptions] = useState("");
  const [zerodhaTokens, setZerodhaTokens] = useState("");
  const [mappingLoading, setMappingLoading] = useState(false);
  const [mappingNotice, setMappingNotice] = useState<string | null>(null);
  const providerHydrated = useRef(false);
  const shoonyaSubscriptionsDirty = useRef(false);
  const zerodhaTokensDirty = useRef(false);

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

      // On a full page reload, restore the selector from the broker that owns
      // the active backend WebSocket. Do not keep overriding a user's new choice
      // during the current page session.
      if (!providerHydrated.current) {
        if (feedStatus.broker === "ZERODHA") setBroker("zerodha");
        else if (feedStatus.broker === "SHOONYA") setBroker("shoonya");
        providerHydrated.current = true;
      }

      // Broker token mappings live with the running backend feed. Restore them
      // after refresh and also show option tokens dynamically added by the scanner.
      if (feedStatus.broker === "ZERODHA" && !zerodhaTokensDirty.current) {
        const mappings = (feedStatus.subscription_mappings ?? [])
          .map((item) => `${item.token}:${item.symbol}`);
        if (mappings.length > 0) setZerodhaTokens(mappings.join("\n"));
      }
      if (feedStatus.broker === "SHOONYA" && !shoonyaSubscriptionsDirty.current) {
        if (feedStatus.shoonya_subscriptions?.length) {
          setShoonyaSubscriptions((current) => {
            const merged = new Set(
              current.split(/[\\n,]+/).map((item) => item.trim()).filter(Boolean),
            );
            for (const item of feedStatus.shoonya_subscriptions ?? []) merged.add(item);
            return [...merged].join(", ");
          });
        }
      }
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

  async function selectProvider(nextBroker: Broker) {
    providerHydrated.current = true;
    setBroker(nextBroker);
    setError(null);
    setMappingNotice(null);
    setMappingLoading(true);

    try {
      const response = await fetch(
        `/api/instruments/feed-defaults?source=${nextBroker.toUpperCase()}`,
        { cache: "no-store" },
      );
      const body = await response.json();
      if (!response.ok) {
        throw new Error(body.detail ?? "Could not load default broker instrument mappings");
      }

      const items = (body.items ?? []) as ProviderDefaultItem[];
      if (nextBroker === "zerodha") {
        const mappings = new Map<number, string>();
        for (const item of items) {
          if (item.token > 0 && item.symbol) mappings.set(item.token, item.symbol);
        }
        // Keep option tokens that are already subscribed to the active Kite socket.
        if (status?.broker === "ZERODHA") {
          for (const item of status.subscription_mappings ?? []) {
            if (item.token > 0 && item.symbol) mappings.set(item.token, item.symbol);
          }
        }
        setZerodhaTokens(
          [...mappings.entries()]
            .sort(([left], [right]) => left - right)
            .map(([token, symbol]) => `${token}:${symbol}`)
            .join("\n"),
        );
        zerodhaTokensDirty.current = false;
      } else {
        const subscriptions = new Set(
          items.map((item) => item.subscription).filter((item): item is string => Boolean(item)),
        );
        if (status?.broker === "SHOONYA") {
          for (const item of status.shoonya_subscriptions ?? []) subscriptions.add(item);
        }
        setShoonyaSubscriptions([...subscriptions].join(", "));
        shoonyaSubscriptionsDirty.current = false;
      }

      setMappingNotice(
        body.ready
          ? body.message
          : body.message ?? "No default index subscriptions found in the synced instrument master.",
      );
    } catch (err) {
      setMappingNotice(null);
      setError(err instanceof Error ? err.message : "Could not load broker instrument mappings");
    } finally {
      setMappingLoading(false);
    }
  }

  async function connectLiveFeed() {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      let payload: unknown;
      if (broker === "shoonya") {
        const subscriptions = shoonyaSubscriptions
          .split(/[\n,]+/)
          .map((item) => item.trim())
          .filter(Boolean);
        if (subscriptions.length === 0) {
          throw new Error("Add Shoonya subscriptions in EXCHANGE|TOKEN format.");
        }
        payload = { subscriptions };
      } else {
        const tokenSymbols: Record<number, string> = {};
        for (const row of zerodhaTokens.split(/[\n,]+/).map((item) => item.trim()).filter(Boolean)) {
          const separator = row.indexOf(":");
          const token = Number(row.slice(0, separator));
          const symbol = row.slice(separator + 1).trim();
          if (separator < 1 || !Number.isSafeInteger(token) || token <= 0 || !symbol) {
            throw new Error("Use one Kite mapping per line: instrument_token:SYMBOL");
          }
          tokenSymbols[token] = symbol;
        }
        if (Object.keys(tokenSymbols).length === 0) {
          throw new Error("Add at least one Kite instrument token and symbol.");
        }
        payload = { token_symbols: tokenSymbols };
      }

      const response = await fetch(`/api/market/connect/${broker}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail ?? "Could not start market feed");
      setNotice(`${broker.toUpperCase()} feed connection started. Waiting for the first tick.`);
      if (broker === "zerodha") zerodhaTokensDirty.current = false;
      else shoonyaSubscriptionsDirty.current = false;
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start market feed");
    } finally {
      setWorking(false);
    }
  }

  async function disconnectFeed() {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const response = await fetch("/api/market/disconnect", { method: "POST" });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail ?? "Could not disconnect market feed");
      setNotice("Market feed disconnected.");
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
      ? `LIVE FEED · ${status.broker ?? status.provider}`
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
          <p className="muted mt-1 text-xs">Live broker ticks or clearly labeled local simulation.</p>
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
          Market feed is stale. Values below are the last received snapshots, not live quotes. Wait for fresh ticks before opening a PAPER position.
        </p>
      )}

      {!error && snapshot?.items.length ? (
        <div className="mt-5 grid gap-3 sm:grid-cols-2">
          {snapshot.items.map((tick) => (
            <article key={tick.symbol} className="rounded-xl border border-slate-800 bg-slate-950/50 p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h4 className="font-semibold">{tick.display_name}</h4>
                  <p className="muted mt-1 text-[11px]">
                    {tick.source === "SIMULATED" ? "Synthetic development data · not exchange prices" : `Live market data · ${tick.source}`}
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
            Set MARKET_DATA_MODE=SIMULATED to preview synthetic development ticks. Real broker feeds require an active broker session and valid instrument tokens.
          </p>
        </div>
      ) : null}

      <div className="mt-6 rounded-xl border border-slate-800 bg-slate-950/40 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2"><Radio size={16} className="text-cyan-300" /><h4 className="text-sm font-semibold">Broker Market Feed</h4></div>
          <button onClick={() => void disconnectFeed()} disabled={working || status?.mode !== "LIVE"} className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 disabled:opacity-40">
            <Unplug size={13} /> Disconnect
          </button>
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-[150px_1fr]">
          <label className="text-xs text-slate-300">
            Provider
            <select
              value={broker}
              onChange={(event) => void selectProvider(event.target.value as Broker)}
              disabled={mappingLoading}
              className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-200"
            >
              <option value="shoonya">Shoonya</option>
              <option value="zerodha">Zerodha / Kite</option>
            </select>
          </label>
          <label className="text-xs text-slate-300">
            {broker === "shoonya"
              ? "Shoonya subscriptions (auto-loaded from master)"
              : "Kite index tokens (auto-loaded from master; one per line)"}
            <textarea
              rows={2}
              value={broker === "shoonya" ? shoonyaSubscriptions : zerodhaTokens}
              onChange={(event) => {
                if (broker === "shoonya") {
                  shoonyaSubscriptionsDirty.current = true;
                  setShoonyaSubscriptions(event.target.value);
                } else {
                  zerodhaTokensDirty.current = true;
                  setZerodhaTokens(event.target.value);
                }
              }}
              placeholder={
                mappingLoading
                  ? "Loading broker index tokens..."
                  : broker === "shoonya"
                    ? "NSE|<token>, NFO|<token>"
                    : "Loading NIFTY 50 and NIFTY BANK from synced master..."
              }
              className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-200 outline-none focus:border-cyan-500"
            />
          </label>
        </div>
        <p className="muted mt-2 text-[11px]">
          Default NIFTY 50 and NIFTY BANK subscriptions load automatically from the synced broker instrument master when you select a provider. You can add custom symbols manually. Connecting a live feed replaces the local simulator; it does not enable order execution.
        </p>
        {mappingNotice && (
          <p className="mt-2 rounded-lg border border-cyan-900 bg-cyan-950/30 p-2 text-[11px] text-cyan-200">
            {mappingNotice}
          </p>
        )}
        <button onClick={() => void connectLiveFeed()} disabled={working || mappingLoading} className="mt-3 inline-flex items-center justify-center gap-2 rounded-lg bg-cyan-400 px-4 py-2 text-xs font-semibold text-slate-950 disabled:opacity-50">
          {working ? "Please wait..." : mappingLoading ? "Loading tokens..." : "Connect Live Feed"}
        </button>
      </div>

      <p className="muted mt-4 text-[11px]">
        Provider: {status?.provider ?? "Unknown"} · Instruments: {status?.instrument_count ?? 0} · Connection: {status?.connection_state ?? "Unknown"}
        {status?.last_tick_at ? ` · Last tick: ${new Date(status.last_tick_at).toLocaleTimeString("en-IN")}` : ""}
      </p>
    </section>
  );
}
