"use client";

import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { CircleAlert, RefreshCw, ShieldCheck, Wallet } from "lucide-react";

type Summary = {
  mode: "PAPER";
  starting_capital: string;
  account_equity: string;
  available_capital: string;
  reserved_capital: string;
  realized_pnl: string;
  unrealized_pnl: string;
  daily_net_pnl: string;
  open_positions: number;
  trades_taken_today: number;
  max_trades_per_day: number;
  max_daily_loss: string;
};

type Trade = {
  id: string;
  source: "SHOONYA" | "ZERODHA" | "SIMULATED";
  symbol: string;
  underlying: string;
  side: "BUY_CE" | "BUY_PE";
  entry_price: string;
  current_price: string;
  stop_loss: string;
  target_price: string;
  lot_size: number;
  lots: number;
  quantity: number;
  estimated_max_loss: string;
  unrealized_pnl: string;
  realized_pnl: string;
  status: "OPEN" | "CLOSED";
  exit_reason: string | null;
  exit_price: string | null;
  created_at: string;
};

type Instrument = {
  source: "SHOONYA" | "ZERODHA";
  exchange: string;
  token: number;
  trading_symbol: string;
  underlying: string;
  instrument_type: string;
  expiry: string | null;
  strike: string | null;
  lot_size: number;
  tick_size: string;
};

type Decision = {
  approved: boolean;
  reason: string;
  lots: number;
  quantity: number;
  risk_budget: number;
  estimated_max_loss: number;
  capital_required: number;
};

type TradeResult = {
  accepted: boolean;
  decision: Decision;
  trade: Trade | null;
};

const money = (value: string | number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(value));

export function PaperTradingPanel() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [trades, setTrades] = useState<Trade[]>([]);
  const [history, setHistory] = useState(false);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [source, setSource] = useState<Trade["source"]>("SIMULATED");
  const [symbol, setSymbol] = useState("");
  const [underlying, setUnderlying] = useState("NIFTY");
  const [side, setSide] = useState<Trade["side"]>("BUY_CE");
  const [entryPrice, setEntryPrice] = useState("100");
  const [stopLoss, setStopLoss] = useState("80");
  const [targetPrice, setTargetPrice] = useState("140");
  const [lotSize, setLotSize] = useState("1");
  const [instrumentToken, setInstrumentToken] = useState("");
  const [confidence, setConfidence] = useState("0.5");
  const [instruments, setInstruments] = useState<Instrument[]>([]);
  const [instrumentSearch, setInstrumentSearch] = useState("");
  const [instrumentLoading, setInstrumentLoading] = useState(false);
  const [instrumentMessage, setInstrumentMessage] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [summaryResponse, tradesResponse] = await Promise.all([
        fetch("/api/paper/summary", { cache: "no-store" }),
        fetch(`/api/paper/trades?status=${history ? "CLOSED" : "OPEN"}&limit=100`, { cache: "no-store" }),
      ]);
      const [summaryBody, tradesBody] = await Promise.all([
        summaryResponse.json(),
        tradesResponse.json(),
      ]);
      if (!summaryResponse.ok) throw new Error(summaryBody.detail ?? "Could not load PAPER account");
      if (!tradesResponse.ok) throw new Error(tradesBody.detail ?? "Could not load PAPER trades");
      setSummary(summaryBody as Summary);
      setTrades((tradesBody.items ?? []) as Trade[]);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "PAPER trading service is unavailable");
    } finally {
      setLoading(false);
    }
  }, [history]);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 3000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const loadInstruments = useCallback(async () => {
    if (source === "SIMULATED") {
      setInstruments([]);
      setInstrumentMessage(null);
      return;
    }
    setInstrumentLoading(true);
    try {
      const params = new URLSearchParams({
        source,
        underlying,
        instrument_type: side === "BUY_CE" ? "CE" : "PE",
        exchange: "NFO",
        limit: "250",
      });
      if (instrumentSearch.trim()) params.set("query", instrumentSearch.trim());
      const response = await fetch(`/api/instruments/search?${params.toString()}`, {
        cache: "no-store",
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail ?? "Could not search instrument master");
      setInstruments((body.items ?? []) as Instrument[]);
      setInstrumentMessage(
        body.items?.length
          ? `${body.total} matching contracts in the synced master.`
          : "No matching contracts. Sync the broker instrument master first.",
      );
    } catch (err) {
      setInstruments([]);
      setInstrumentMessage(err instanceof Error ? err.message : "Instrument search failed");
    } finally {
      setInstrumentLoading(false);
    }
  }, [source, underlying, side, instrumentSearch]);

  useEffect(() => {
    void loadInstruments();
  }, [loadInstruments]);

  async function syncInstrumentMaster() {
    if (source === "SIMULATED") return;
    setWorking(true);
    setError(null);
    setInstrumentMessage(null);
    try {
      const response = await fetch(`/api/instruments/sync/${source.toLowerCase()}`, {
        method: "POST",
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail ?? "Instrument master sync failed");
      setInstrumentMessage(
        `Synced ${body.instrument_count} ${source} instruments across ${body.exchange_count} exchanges.`,
      );
      await loadInstruments();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Instrument master sync failed");
    } finally {
      setWorking(false);
    }
  }

  function selectInstrument(token: string) {
    const selected = instruments.find((item) => String(item.token) === token);
    if (!selected) return;
    setSymbol(
      selected.source === "SHOONYA"
        ? `${selected.exchange}:${selected.token}`
        : selected.trading_symbol,
    );
    setInstrumentToken(String(selected.token));
    setLotSize(String(selected.lot_size));
    setInstrumentMessage(
      `Selected ${selected.trading_symbol}; lot size ${selected.lot_size}. Add its token mapping to Market Overview before opening a paper position.`,
    );
  }

  async function openTrade(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const payload = {
        source,
        symbol: symbol.trim(),
        underlying: underlying.trim().toUpperCase(),
        side,
        entry_price: Number(entryPrice),
        stop_loss: Number(stopLoss),
        target_price: Number(targetPrice),
        lot_size: Number(lotSize),
        ai_confidence: Number(confidence),
        strategy_id: "MANUAL",
        ...(instrumentToken.trim() ? { instrument_token: Number(instrumentToken) } : {}),
        signal_key: crypto.randomUUID(),
      };
      const response = await fetch("/api/paper/trades", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const body = (await response.json()) as TradeResult & { detail?: string };
      if (!response.ok) throw new Error(body.detail ?? "PAPER entry failed");
      if (!body.accepted) {
        setNotice(`Entry rejected by Risk Engine: ${body.decision.reason}`);
      } else if (body.trade) {
        setNotice(
          `PAPER trade opened: ${body.trade.quantity} qty / ${body.trade.lots} lots. Estimated max loss ${money(body.decision.estimated_max_loss)}.`,
        );
        setHistory(false);
      }
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "PAPER entry failed");
    } finally {
      setWorking(false);
    }
  }

  async function closeTrade(trade: Trade) {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const response = await fetch(`/api/paper/trades/${trade.id}/close`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ exit_price: Number(trade.current_price), reason: "MANUAL" }),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail ?? "Could not close PAPER trade");
      setNotice(`PAPER trade closed at ${money(trade.current_price)}.`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not close PAPER trade");
    } finally {
      setWorking(false);
    }
  }

  return (
    <section className="panel mt-6 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <ShieldCheck className="text-emerald-300" size={18} />
            <h3 className="font-semibold">PAPER Trading & Risk</h3>
            <span className="rounded-full border border-emerald-800 bg-emerald-950/40 px-2 py-1 text-[10px] font-semibold text-emerald-300">SIMULATION ONLY</span>
          </div>
          <p className="muted mt-1 text-xs">Persistent trade journal · code-enforced sizing · automatic premium SL/Target on matching option ticks.</p>
        </div>
        <button onClick={() => void refresh()} disabled={loading} className="rounded-lg border border-slate-700 p-2 text-slate-300 hover:bg-slate-800 disabled:opacity-50" aria-label="Refresh paper trading">
          <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
        </button>
      </div>

      {error && (
        <div className="mt-4 flex items-start gap-2 rounded-lg border border-rose-900 bg-rose-950/30 p-3 text-xs text-rose-200">
          <CircleAlert size={15} className="mt-0.5 shrink-0" /><span>{error}</span>
        </div>
      )}
      {notice && <p className="mt-4 rounded-lg border border-cyan-900 bg-cyan-950/30 p-3 text-xs text-cyan-200">{notice}</p>}

      <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Metric label="Paper Equity" value={summary ? money(summary.account_equity) : "—"} icon={<Wallet size={15} />} />
        <Metric label="Available Capital" value={summary ? money(summary.available_capital) : "—"} />
        <Metric label="Realized P&L" value={summary ? money(summary.realized_pnl) : "—"} positive={Number(summary?.realized_pnl ?? 0) >= 0} />
        <Metric label="Unrealized P&L" value={summary ? money(summary.unrealized_pnl) : "—"} positive={Number(summary?.unrealized_pnl ?? 0) >= 0} />
      </div>

      {summary && (
        <div className="muted mt-3 flex flex-wrap gap-x-5 gap-y-2 text-[11px]">
          <span>Starting capital: {money(summary.starting_capital)}</span>
          <span>Reserved: {money(summary.reserved_capital)}</span>
          <span>Today P&L: {money(summary.daily_net_pnl)}</span>
          <span>Open positions: {summary.open_positions}</span>
          <span>Trades today: {summary.trades_taken_today}/{summary.max_trades_per_day}</span>
          <span>Daily loss limit: {money(summary.max_daily_loss)}</span>
        </div>
      )}

      <div className="mt-6 grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
        <form onSubmit={openTrade} className="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
          <h4 className="text-sm font-semibold">Open Paper Position</h4>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <Field label="Market data source">
              <select value={source} onChange={(e) => setSource(e.target.value as Trade["source"])} className="field">
                <option value="SIMULATED">SIMULATED</option><option value="SHOONYA">SHOONYA</option><option value="ZERODHA">ZERODHA</option>
              </select>
            </Field>
            <Field label="Underlying">
              <select value={underlying} onChange={(e) => setUnderlying(e.target.value)} className="field">
                <option value="NIFTY">NIFTY</option><option value="BANKNIFTY">BANKNIFTY</option>
              </select>
            </Field>
            <Field label="Instrument master contract">
              <select
                value={instrumentToken}
                onChange={(event) => selectInstrument(event.target.value)}
                disabled={source === "SIMULATED" || instrumentLoading || instruments.length === 0}
                className="field"
              >
                <option value="">
                  {source === "SIMULATED"
                    ? "Manual demo symbol"
                    : instrumentLoading
                      ? "Loading contracts..."
                      : instruments.length
                        ? "Select synced option contract"
                        : "No contracts — sync master"}
                </option>
                {instruments.map((item) => (
                  <option key={`${item.exchange}:${item.token}`} value={String(item.token)}>
                    {item.trading_symbol} · {item.expiry ?? "—"} · {item.lot_size} lot
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Search trading symbol">
              <input
                value={instrumentSearch}
                onChange={(event) => setInstrumentSearch(event.target.value)}
                disabled={source === "SIMULATED"}
                className="field"
                placeholder="NIFTY27JAN..."
              />
            </Field>
            <Field label="Option symbol (must match feed)">
              <input value={symbol} onChange={(e) => setSymbol(e.target.value)} required maxLength={100} placeholder="Example: NFO:123456" className="field" />
            </Field>
            <Field label="Side">
              <select value={side} onChange={(e) => setSide(e.target.value as Trade["side"])} className="field">
                <option value="BUY_CE">BUY CE</option><option value="BUY_PE">BUY PE</option>
              </select>
            </Field>
            <Field label="Entry premium (₹)">
              <input type="number" min="0.05" step="0.05" value={entryPrice} onChange={(e) => setEntryPrice(e.target.value)} required className="field" />
            </Field>
            <Field label="Stop loss premium (₹)">
              <input type="number" min="0.05" step="0.05" value={stopLoss} onChange={(e) => setStopLoss(e.target.value)} required className="field" />
            </Field>
            <Field label="Target premium (₹)">
              <input type="number" min="0.05" step="0.05" value={targetPrice} onChange={(e) => setTargetPrice(e.target.value)} required className="field" />
            </Field>
            <Field label="Contract lot size">
              <input type="number" min="1" step="1" value={lotSize} onChange={(e) => setLotSize(e.target.value)} required className="field" />
            </Field>
            <Field label="Instrument token (optional)">
              <input type="number" min="1" step="1" value={instrumentToken} onChange={(e) => setInstrumentToken(e.target.value)} className="field" placeholder="Current broker token" />
            </Field>
            <Field label="Signal confidence factor (0–1)">
              <input type="number" min="0" max="1" step="0.05" value={confidence} onChange={(e) => setConfidence(e.target.value)} required className="field" />
            </Field>
          </div>
          {source !== "SIMULATED" && (
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={() => void syncInstrumentMaster()}
                disabled={working || instrumentLoading}
                className="rounded-lg border border-cyan-800 px-3 py-2 text-xs font-medium text-cyan-200 disabled:opacity-50"
              >
                {working ? "Syncing..." : "Sync Instrument Master"}
              </button>
              <button
                type="button"
                onClick={() => void loadInstruments()}
                disabled={instrumentLoading}
                className="rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 disabled:opacity-50"
              >
                Refresh Contracts
              </button>
              <span className="muted text-[11px]">
                {instrumentMessage ?? "Master not loaded"}
              </span>
            </div>
          )}
          {instrumentMessage && source === "SIMULATED" && (
            <p className="muted mt-2 text-[11px]">{instrumentMessage}</p>
          )}
          <p className="muted mt-3 text-[11px]">SL/Target here are option-premium prices, not underlying index levels. Enter the exact live feed symbol (Shoonya is normalized as EXCHANGE:TOKEN). Lot size must come from the current contract master.</p>
          <button disabled={working} className="mt-4 w-full rounded-lg bg-emerald-400 px-4 py-2.5 text-xs font-semibold text-slate-950 disabled:opacity-50">
            {working ? "Processing..." : "Open PAPER Trade"}
          </button>
        </form>

        <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
          <div className="flex items-center justify-between gap-3">
            <h4 className="text-sm font-semibold">{history ? "Closed Trade History" : "Open Positions"}</h4>
            <div className="flex rounded-lg border border-slate-700 p-1 text-[11px]">
              <button type="button" onClick={() => setHistory(false)} className={history ? "rounded px-2 py-1 text-slate-400" : "rounded bg-slate-700 px-2 py-1 text-white"}>Open</button>
              <button type="button" onClick={() => setHistory(true)} className={history ? "rounded bg-slate-700 px-2 py-1 text-white" : "rounded px-2 py-1 text-slate-400"}>History</button>
            </div>
          </div>
          <div className="mt-3 space-y-3">
            {trades.length === 0 && <p className="muted rounded-lg border border-dashed border-slate-700 p-6 text-center text-xs">{loading ? "Loading trades..." : history ? "No closed paper trades yet." : "No open paper positions."}</p>}
            {trades.map((trade) => (
              <article key={trade.id} className="rounded-lg border border-slate-800 p-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="font-medium text-sm">{trade.symbol}</p>
                    <p className="muted mt-1 text-[11px]">{trade.underlying} · {trade.side.replace("_", " ")} · {trade.source}</p>
                  </div>
                  <strong className={Number(history ? trade.realized_pnl : trade.unrealized_pnl) >= 0 ? "text-sm text-emerald-300" : "text-sm text-rose-300"}>
                    {money(history ? trade.realized_pnl : trade.unrealized_pnl)}
                  </strong>
                </div>
                <div className="muted mt-3 grid grid-cols-3 gap-2 text-[11px]">
                  <div>Entry<strong className="mt-1 block text-slate-200">{money(trade.entry_price)}</strong></div>
                  <div>Current<strong className="mt-1 block text-slate-200">{money(trade.current_price)}</strong></div>
                  <div>Qty<strong className="mt-1 block text-slate-200">{trade.quantity} ({trade.lots} lots)</strong></div>
                  <div>SL<strong className="mt-1 block text-rose-300">{money(trade.stop_loss)}</strong></div>
                  <div>Target<strong className="mt-1 block text-emerald-300">{money(trade.target_price)}</strong></div>
                  <div>Risk<strong className="mt-1 block text-slate-200">{money(trade.estimated_max_loss)}</strong></div>
                </div>
                {history ? (
                  <p className="muted mt-2 text-[11px]">Exit: {trade.exit_price ? money(trade.exit_price) : "—"} · {trade.exit_reason ?? "—"}</p>
                ) : (
                  <button type="button" disabled={working} onClick={() => void closeTrade(trade)} className="mt-3 rounded-md border border-slate-700 px-3 py-1.5 text-[11px] text-slate-300 hover:bg-slate-800 disabled:opacity-50">
                    Close at current mark
                  </button>
                )}
              </article>
            ))}
          </div>
        </div>
      </div>
      <p className="muted mt-4 text-[11px]">The PAPER OMS never submits broker orders. Auto SL/Target executes only when matching option ticks arrive through the selected market feed. If the stream is disconnected, use a manual close and do not assume stop protection.</p>
    </section>
  );
}

function Metric({ label, value, icon, positive }: { label: string; value: string; icon?: ReactNode; positive?: boolean }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-3">
      <div className="muted flex items-center gap-2 text-[11px]">{icon}{label}</div>
      <p className={positive === undefined ? "mt-2 text-lg font-semibold tabular-nums" : positive ? "mt-2 text-lg font-semibold tabular-nums text-emerald-300" : "mt-2 text-lg font-semibold tabular-nums text-rose-300"}>{value}</p>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="block text-[11px] text-slate-300">{label}{children}</label>;
}
