"use client";

import { useState } from "react";
import { BrainCircuit, CircleAlert, ShieldCheck } from "lucide-react";

type MarketTick = {
  symbol: string;
  display_name: string;
  last_price: number;
  open_price: number;
  high_price: number;
  low_price: number;
  previous_close: number;
  change: number;
  change_percent: number;
  volume: number;
  timestamp: string;
  source: "SIMULATED" | "SHOONYA" | "ZERODHA";
};

type Advisory = {
  verdict: "SUPPORTS" | "CAUTION" | "NO_OPINION";
  confidence: number;
  rationale: string[];
  risk_flags: string[];
  advisory_only: true;
  model: string;
};

const MARKET_API = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8020/api").replace(/\/$/, "");

export function AIAdvisoryPanel() {
  const [underlying, setUnderlying] = useState<"NIFTY" | "BANKNIFTY">("NIFTY");
  const [result, setResult] = useState<Advisory | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function reviewSignal() {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const marketResponse = await fetch(`${MARKET_API}/market/snapshot`, {
        cache: "no-store",
      });
      const marketBody = await marketResponse.json();
      if (!marketResponse.ok) {
        throw new Error("Market data service is unavailable.");
      }
      const expectedSymbol = underlying === "NIFTY" ? "NIFTY50" : "BANKNIFTY";
      const tick = (marketBody.items as MarketTick[]).find(
        (item) => item.symbol === expectedSymbol,
      );
      if (!tick) throw new Error(`No current ${underlying} market tick is available.`);

      const tolerance = 0.025;
      const openEqualsLow = Math.abs(tick.open_price - tick.low_price) <= tolerance;
      const openEqualsHigh = Math.abs(tick.open_price - tick.high_price) <= tolerance;
      if (openEqualsLow === openEqualsHigh) {
        throw new Error("Current candle does not show a clear Open=Low or Open=High pattern.");
      }
      if (openEqualsLow && tick.last_price < tick.open_price) {
        throw new Error("Open=Low pattern is not holding above the open price.");
      }
      if (openEqualsHigh && tick.last_price > tick.open_price) {
        throw new Error("Open=High pattern is not holding below the open price.");
      }

      const isCall = openEqualsLow;
      const signal = {
        strategy_id: "OPEN_EQUALS_LOW_HIGH",
        underlying,
        side: isCall ? "BUY_CE" : "BUY_PE",
        underlying_price: tick.last_price,
        trigger_price: tick.last_price,
        underlying_stop_price: isCall ? tick.last_price - 20 : tick.last_price + 20,
        underlying_target_price: isCall ? tick.last_price + 40 : tick.last_price - 40,
        reason: isCall ? "OPEN_EQUALS_LOW_BULLISH" : "OPEN_EQUALS_HIGH_BEARISH",
        created_at: tick.timestamp,
      };

      const response = await fetch("/api/ai/advisory", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ signal, market_context: [tick] }),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail ?? "AI advisory request failed");
      setResult(body as Advisory);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not review this signal");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel mt-6 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <BrainCircuit className="text-violet-300" size={18} />
            <h3 className="font-semibold">AI Decision Review</h3>
            <span className="rounded-full border border-violet-800 bg-violet-950/40 px-2 py-1 text-[10px] font-semibold text-violet-200">ADVISORY ONLY</span>
          </div>
          <p className="muted mt-1 text-xs">Reviews an existing deterministic Open=Low / Open=High signal. It cannot create or execute orders.</p>
        </div>
        <div className="flex items-center gap-2">
          <select value={underlying} onChange={(event) => setUnderlying(event.target.value as "NIFTY" | "BANKNIFTY")} className="field mt-0 w-auto">
            <option value="NIFTY">NIFTY 50</option>
            <option value="BANKNIFTY">BANKNIFTY</option>
          </select>
          <button onClick={() => void reviewSignal()} disabled={busy} className="rounded-lg bg-violet-400 px-4 py-2 text-xs font-semibold text-slate-950 disabled:opacity-50">
            {busy ? "Reviewing..." : "Review Current Signal"}
          </button>
        </div>
      </div>

      {error && (
        <div className="mt-4 flex items-start gap-2 rounded-lg border border-rose-900 bg-rose-950/30 p-3 text-xs text-rose-200">
          <CircleAlert size={15} className="mt-0.5 shrink-0" /><span>{error}</span>
        </div>
      )}

      {result && (
        <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/50 p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <strong className="text-sm">{result.verdict.replace("_", " ")}</strong>
            <span className="muted text-xs">Model: {result.model} · Confidence: {(result.confidence * 100).toFixed(0)}%</span>
          </div>
          <ul className="mt-3 space-y-2 text-xs text-slate-300">
            {result.rationale.map((item, index) => <li key={index}>• {item}</li>)}
          </ul>
          {result.risk_flags.length > 0 && (
            <p className="mt-3 text-xs text-amber-200">Risk flags: {result.risk_flags.join(", ")}</p>
          )}
          <p className="mt-3 flex items-center gap-2 text-[11px] text-emerald-300">
            <ShieldCheck size={13} /> This output is advisory only. Deterministic Risk Engine remains the final gate.
          </p>
        </div>
      )}

      {!result && !error && (
        <p className="muted mt-4 text-[11px]">
          Requires OPENAI_API_KEY and OPENAI_MODEL in backend/.env. Synthetic market data is not valid evidence for real trading.
        </p>
      )}
    </section>
  );
}
