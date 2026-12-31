import { Activity, BrainCircuit, ShieldCheck, Wallet } from "lucide-react";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { StatusCard } from "../components/status-card";
import { BrokerPanel } from "../components/broker-panel";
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
        <StatusCard label="Market Feed" value="Awaiting Market Data" detail="No live feed connected in Phase 1" />
        <StatusCard label="AI Engine" value="Not Configured" detail="OpenAI integration is planned for a later phase" />
        <StatusCard label="Execution Broker" value="None Selected" detail="Shoonya / Zerodha adapters are not active" />
        <StatusCard label="Trading Safety" value="Paper Only" detail="Live order execution is not implemented" />
      </div>
      <BrokerPanel />
      <div className="mt-6 grid gap-4 xl:grid-cols-3">
        <section className="panel p-5 xl:col-span-2"><div className="flex items-center gap-2"><Activity className="text-cyan-300" size={18}/><h3 className="font-semibold">Market Overview</h3></div><div className="mt-8 grid gap-4 sm:grid-cols-2">{["NIFTY 50", "BANKNIFTY"].map((name) => <div key={name} className="rounded-xl border border-slate-800 bg-slate-900/50 p-5"><p className="muted text-sm">{name}</p><p className="mt-3 text-lg font-medium">Awaiting Market Data</p><p className="muted mt-2 text-xs">Live prices will appear after broker feed integration.</p></div>)}</div></section>
        <section className="panel p-5"><div className="flex items-center gap-2"><ShieldCheck className="text-emerald-300" size={18}/><h3 className="font-semibold">Safety Controls</h3></div><div className="mt-6 space-y-4 text-sm"><p className="flex items-center justify-between"><span className="muted">Trading Mode</span><strong>PAPER</strong></p><p className="flex items-center justify-between"><span className="muted">Live Trading</span><strong className="text-rose-300">Disabled</strong></p><p className="flex items-center justify-between"><span className="muted">Order Execution</span><strong>Not Available</strong></p></div></section>
      </div>
      <section className="panel mt-6 p-5"><div className="flex items-center gap-2"><BrainCircuit className="text-violet-300" size={18}/><h3 className="font-semibold">AI Decision Center</h3></div><p className="muted mt-3 text-sm">AI analysis will be available after market data validation, prompt versioning, structured output validation and independent risk approval are implemented.</p></section>
      <footer className="muted mt-8 flex items-center gap-2 text-xs"><Wallet size={14}/> Phase 1 foundation · No trading activity is being performed.</footer>
    </section>
  </main>;
}
