import { Activity, BrainCircuit, ShieldCheck, Wallet } from "lucide-react";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { StatusCard } from "../components/status-card";
import { BrokerPanel } from "../components/broker-panel";
import { MarketOverview } from "../components/market-overview";
import { PaperTradingPanel } from "../components/paper-trading-panel";
import { hasValidDashboardSession, SESSION_COOKIE_NAME } from "../lib/server-auth";

const nav = ["Overview", "AI Analysis", "Strategies", "Signals", "Positions", "Orders", "Backtesting", "Broker Accounts", "Risk Controller", "Settings"];

export default async function DashboardPage() {
  const cookieStore = await cookies();
  const session = cookieStore.get(SESSION_COOKIE_NAME)?.value;
  if (!hasValidDashboardSession(session)) redirect("/login");

  return <main className="min-h-screen md:flex">
    <aside className="border-b border-slate-800 p-5 md:min-h-screen md:w-64 md:border-b-0 md:border-r">
      <div className="flex items-center gap-3"><div className="rounded-xl bg-cyan-400/10 p-2 text-cyan-300"><Activity /></div><div><h1 className="font-semibold">AI Trading</h1><p className="muted text-xs">Terminal · Broker Integration</p></div></div>
      <nav className="mt-8 grid grid-cols-2 gap-2 md:grid-cols-1">{nav.map((item, i) => <div key={item} className={`rounded-lg px-3 py-2 text-sm ${i === 0 ? "bg-slate-800 text-white" : "text-slate-400"}`}>{item}</div>)}</nav>
    </aside>
    <section className="min-w-0 flex-1 p-5 md:p-8">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div><p className="muted text-sm">Trading workspace</p><h2 className="mt-1 text-2xl font-semibold">System Overview</h2><p className="muted mt-2 text-sm">NIFTY 50 · BANKNIFTY · Options</p></div>
        <div className="flex items-center gap-3">
          <div className="rounded-full border border-emerald-700/50 bg-emerald-950/40 px-4 py-2 text-xs text-emerald-300">PAPER MODE · LIVE DISABLED</div>
          <form action="/api/auth/logout" method="post">
            <button className="rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800">Sign out</button>
          </form>
        </div>
      </header>
      <div className="mt-7 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatusCard label="Market Feed" value="Market Feed Engine" detail="SIMULATED or a single authenticated broker feed" />
        <StatusCard label="AI Engine" value="Not Configured" detail="OpenAI integration is planned for a later phase" />
        <StatusCard label="Broker Market Data" value="Shoonya / Zerodha" detail="Start one authenticated feed from Market Overview" />
        <StatusCard label="Trading Safety" value="Paper Only" detail="Live order execution is not implemented" />
      </div>
      <BrokerPanel />
      <div className="mt-6 grid gap-4 xl:grid-cols-3">
        <MarketOverview />
        <section className="panel p-5"><div className="flex items-center gap-2"><ShieldCheck className="text-emerald-300" size={18}/><h3 className="font-semibold">Safety Controls</h3></div><div className="mt-6 space-y-4 text-sm"><p className="flex items-center justify-between"><span className="muted">Trading Mode</span><strong>PAPER</strong></p><p className="flex items-center justify-between"><span className="muted">Live Trading</span><strong className="text-rose-300">Disabled</strong></p><p className="flex items-center justify-between"><span className="muted">Order Execution</span><strong>Not Available</strong></p></div></section>
      </div>
      <PaperTradingPanel />
      <section className="panel mt-6 p-5"><div className="flex items-center gap-2"><BrainCircuit className="text-violet-300" size={18}/><h3 className="font-semibold">AI Decision Center</h3></div><p className="muted mt-3 text-sm">AI analysis remains advisory-only and is not yet allowed to create signals or orders. Deterministic risk validation is enforced independently.</p></section>
      <footer className="muted mt-8 flex items-center gap-2 text-xs"><Wallet size={14}/> Local-first development · Synthetic data only · Live trading disabled.</footer>
    </section>
  </main>;
}
