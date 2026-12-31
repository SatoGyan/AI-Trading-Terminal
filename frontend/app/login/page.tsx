"use client";

import { useState, type FormEvent } from "react";
import { LockKeyhole, ShieldCheck } from "lucide-react";

export default function LoginPage() {
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "Login failed");
      window.location.assign("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
      setPassword("");
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-10">
      <section className="panel w-full max-w-md p-7">
        <div className="flex items-center gap-3">
          <div className="rounded-xl bg-cyan-400/10 p-3 text-cyan-300"><ShieldCheck size={22} /></div>
          <div>
            <h1 className="text-xl font-semibold">AI Trading Terminal</h1>
            <p className="muted mt-1 text-xs">Private dashboard access</p>
          </div>
        </div>
        <form onSubmit={submit} className="mt-8 space-y-4">
          <label className="block text-sm text-slate-300" htmlFor="password">Dashboard password</label>
          <div className="flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-950 px-3">
            <LockKeyhole size={16} className="text-slate-500" />
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className="w-full bg-transparent py-3 text-sm outline-none"
              required
            />
          </div>
          {error && <p className="text-sm text-rose-300">{error}</p>}
          <button
            type="submit"
            disabled={busy || !password}
            className="w-full rounded-lg bg-cyan-400 px-4 py-3 text-sm font-semibold text-slate-950 disabled:opacity-50"
          >
            {busy ? "Signing in..." : "Sign in"}
          </button>
        </form>
        <p className="muted mt-6 text-xs">
          Your password is verified on the server. The browser receives only a short-lived HttpOnly session cookie.
        </p>
      </section>
    </main>
  );
}
