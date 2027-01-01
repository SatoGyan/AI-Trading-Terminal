"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, CircleAlert, Pause, Play, RefreshCw, ShieldCheck } from "lucide-react";

type AutomationStatus = {
  enabled: boolean;
  status: string;
  strategy_id: string;
  mode: "PAPER";
  source: string | null;
  feed_state: string | null;
  feed_ready: boolean;
  last_scan_at: string | null;
  last_signal_at: string | null;
  last_error: string | null;
  signals_created: number;
  paper_trades_opened: number;
  scan_interval_seconds: number;
  fno_universe_size: number;
  fresh_fno_ticks: number;
  last_scan_reason: string;
  top_movers_limit: number;
  top_gainers: Array<{ symbol: string; change_percent: number; last_price: number }>;
  top_losers: Array<{ symbol: string; change_percent: number; last_price: number }>;
  option_stop_loss_pct: number;
  option_target_pct: number;
};

type StrategySignal = {
  id: string;
  source: string;
  underlying: string;
  side: string;
  option_symbol: string;
  status: string;
  option_entry_price: string | null;
  option_stop_loss: string | null;
  option_target_price: string | null;
  risk_reason: string | null;
  created_at: string;
};

function timeLabel(value: string | null) {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? "—"
    : parsed.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function statusTone(status: string) {
  if (status === "ACTIVE_PAPER_SCANNER") return "text-emerald-300";
  if (status === "DISABLED") return "text-slate-400";
  if (status === "WAITING_FOR_FRESH_LIVE_FEED" || status === "WAITING_FOR_FRESH_LIVE_TICKS") {
    return "text-amber-300";
  }
  return "text-cyan-300";
}

export function StrategyAutomationPanel() {
  const [status, setStatus] = useState<AutomationStatus | null>(null);
  const [signals, setSignals] = useState<StrategySignal[]>([]);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [statusResponse, signalsResponse] = await Promise.all([
        fetch("/api/strategy/automation/status", { cache: "no-store" }),
        fetch("/api/strategy/automation/signals", { cache: "no-store" }),
      ]);
      const [statusBody, signalsBody] = await Promise.all([
        statusResponse.json(),
        signalsResponse.json(),
      ]);
      if (!statusResponse.ok) throw new Error(statusBody.detail ?? "Could not load strategy automation");
      if (!signalsResponse.ok) throw new Error(signalsBody.detail ?? "Could not load strategy signals");
      setStatus(statusBody as AutomationStatus);
      setSignals((signalsBody.items ?? []) as StrategySignal[]);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Strategy automation is unavailable");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 3000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  async function setEnabled(action: "start" | "stop") {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const response = await fetch(`/api/strategy/automation/${action}`, { method: "POST" });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail ?? "Could not update strategy automation");
      setNotice(body.message ?? (action === "start" ? "Automation armed." : "Automation paused."));
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update strategy automation");
    } finally {
      setWorking(false);
    }
  }

  return (
    <section className="panel mt-6 p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Activity className="text-cyan-300" size={18} />
            <h3 className="font-semibold">Strategy Automation</h3>
            <span className="rounded-full border border-emerald-800 bg-emerald-950/40 px-2 py-1 text-[10px] font-semibold text-emerald-300">
              PAPER ONLY
            </span>
          </div>
          <p className="muted mt-1 text-xs">
            Top 20 F&O Gainers / Top 20 F&O Losers · Open=Low → BUY CE · Open=High → BUY PE
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => void refresh()}
            disabled={loading || working}
            aria-label="Refresh automation status"
            className="rounded-lg border border-slate-700 p-2 text-slate-300 hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
          </button>
          {status?.enabled ? (
            <button
              onClick={() => void setEnabled("stop")}
              disabled={working}
              className="inline-flex items-center gap-2 rounded-lg border border-rose-800 px-3 py-2 text-xs font-semibold text-rose-200 disabled:opacity-50"
            >
              <Pause size={13} /> {working ? "Please wait..." : "Pause Automation"}
            </button>
          ) : (
            <button
              onClick={() => void setEnabled("start")}
              disabled={working}
              className="inline-flex items-center gap-2 rounded-lg bg-emerald-400 px-3 py-2 text-xs font-semibold text-slate-950 disabled:opacity-50"
            >
              <Play size={13} /> {working ? "Please wait..." : "Start PAPER Automation"}
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="mt-4 flex items-start gap-2 rounded-lg border border-rose-900 bg-rose-950/30 p-3 text-xs text-rose-200">
          <CircleAlert size={15} className="mt-0.5 shrink-0" /><span>{error}</span>
        </div>
      )}
      {notice && <p className="mt-4 rounded-lg border border-cyan-900 bg-cyan-950/30 p-3 text-xs text-cyan-200">{notice}</p>}

      <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Metric label="Scheduler" value={status?.enabled ? "ARMED" : "DISABLED"} tone={status?.enabled ? "text-emerald-300" : "text-slate-400"} />
        <Metric label="Current status" value={status?.status ?? (loading ? "Loading..." : "UNKNOWN")} tone={status ? statusTone(status.status) : "text-slate-400"} />
        <Metric label="Signals recorded" value={String(status?.signals_created ?? 0)} />
        <Metric label="PAPER entries" value={String(status?.paper_trades_opened ?? 0)} tone="text-emerald-300" />
        <Metric label="F&O universe" value={String(status?.fno_universe_size ?? 0)} />
        <Metric label="Fresh F&O quotes" value={String(status?.fresh_fno_ticks ?? 0)} tone="text-cyan-300" />
      </div>

      <div className="muted mt-4 flex flex-wrap gap-x-5 gap-y-2 text-[11px]">
        <span>Broker: {status?.source ?? "Not selected"}</span>
        <span>Feed: {status?.feed_state ?? "Unknown"}</span>
        <span>Fresh live feed: {status?.feed_ready ? "Yes" : "No"}</span>
        <span>Last scan: {timeLabel(status?.last_scan_at ?? null)}</span>
        <span>Last signal: {timeLabel(status?.last_signal_at ?? null)}</span>
        <span>Scan interval: {status?.scan_interval_seconds ?? 2}s</span>
      </div>

      <div className="mt-4 flex flex-wrap items-start gap-2 rounded-lg border border-amber-900/70 bg-amber-950/20 p-3 text-[11px] text-amber-100">
        <ShieldCheck size={14} className="mt-0.5 shrink-0" />
        <div>
          Zerodha scans the synced F&O equity/index universe during weekdays from 09:15–15:30 IST.
          Every cycle ranks the top 20 gainers and top 20 losers, then applies Open=Low / Open=High.
          It automatically subscribes the selected option, then waits for a valid option premium tick.
          PAPER premium exits are {status?.option_stop_loss_pct ?? 20}% stop loss and {status?.option_target_pct ?? 40}% target.
          No broker order is submitted. A stale/disconnected feed blocks new entries.
        </div>
      </div>
      <p className="muted mt-3 text-[11px]">
        Last scan result: <span className="text-slate-200">{status?.last_scan_reason?.replaceAll("_", " ") ?? "Waiting for first scan"}</span>
      </p>
      {status?.last_error && (
        <p className="mt-2 text-xs text-rose-300">Last issue: {status.last_error}</p>
      )}

      <div className="mt-5 grid gap-3 lg:grid-cols-2">
        <MoverList title="Top 20 F&O Gainers" items={status?.top_gainers ?? []} positive />
        <MoverList title="Top 20 F&O Losers" items={status?.top_losers ?? []} positive={false} />
      </div>

      <div className="mt-5">
        <div className="mb-2 flex items-center justify-between gap-3">
          <h4 className="text-sm font-semibold">Recent Strategy Signals</h4>
          <span className="muted text-[11px]">{signals.length} records</span>
        </div>
        {signals.length === 0 ? (
          <p className="muted rounded-lg border border-dashed border-slate-700 p-5 text-center text-xs">
            No automated signals recorded yet.
          </p>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-slate-800">
            <table className="w-full min-w-[700px] text-left text-xs">
              <thead className="bg-slate-900/80 text-slate-400">
                <tr>
                  <th className="px-3 py-2">Underlying</th>
                  <th className="px-3 py-2">Option</th>
                  <th className="px-3 py-2">Side</th>
                  <th className="px-3 py-2">Premium</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Time</th>
                </tr>
              </thead>
              <tbody>
                {signals.map((signal) => (
                  <tr key={signal.id} className="border-t border-slate-800 text-slate-300">
                    <td className="px-3 py-2">{signal.underlying}</td>
                    <td className="px-3 py-2 font-medium">{signal.option_symbol}</td>
                    <td className="px-3 py-2">{signal.side.replace("_", " ")}</td>
                    <td className="px-3 py-2 tabular-nums">
                      {signal.option_entry_price ?? "Waiting"}
                      {signal.option_stop_loss && signal.option_target_price
                        ? ` · SL ${signal.option_stop_loss} / T ${signal.option_target_price}`
                        : ""}
                    </td>
                    <td className="px-3 py-2">{signal.status.replaceAll("_", " ")}</td>
                    <td className="px-3 py-2">{timeLabel(signal.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}

function MoverList({
  title,
  items,
  positive,
}: {
  title: string;
  items: Array<{ symbol: string; change_percent: number; last_price: number }>;
  positive: boolean;
}) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <h4 className="text-xs font-semibold">{title}</h4>
        <span className="muted text-[10px]">{items.length} symbols</span>
      </div>
      {items.length === 0 ? (
        <p className="muted rounded-lg border border-dashed border-slate-800 p-3 text-center text-[11px]">
          Waiting for fresh Zerodha F&O quotes.
        </p>
      ) : (
        <div className="space-y-1">
          {items.slice(0, 20).map((item) => (
            <div key={item.symbol} className="flex items-center justify-between gap-3 text-[11px]">
              <span className="truncate font-medium text-slate-300">{item.symbol}</span>
              <span className={positive ? "shrink-0 tabular-nums text-emerald-300" : "shrink-0 tabular-nums text-rose-300"}>
                {item.change_percent > 0 ? "+" : ""}{item.change_percent.toFixed(2)}%
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function Metric({ label, value, tone = "text-slate-100" }: { label: string; value: string; tone?: string }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-3">
      <p className="muted text-[11px]">{label}</p>
      <p className={`mt-2 text-sm font-semibold ${tone}`}>{value}</p>
    </div>
  );
}
