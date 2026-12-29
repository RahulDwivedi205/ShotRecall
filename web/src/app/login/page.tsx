"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { DemoButton } from "@/components/DemoButton";
import { api, saveSession } from "@/lib/api";
import type { User } from "@/lib/types";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [form, setForm] = useState({ email: "", password: "", name: "", handedness: "R", role: "player" });
  const [next, setNext] = useState<string | null>(null);

  // ?mode=signup&next=/join/... from a coach's invite link (read here to keep the page static)
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    if (q.get("mode") === "signup") setMode("signup");
    const n = q.get("next");
    if (n?.startsWith("/") && !n.startsWith("//")) setNext(n);
  }, []);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body = mode === "login" ? { email: form.email, password: form.password } : form;
      const r = await api<{ token: string; user: User }>(`/auth/${mode}`, { method: "POST", body: JSON.stringify(body), auth: false });
      saveSession(r.token, r.user);
      router.push(next ?? (r.user.role === "coach" ? "/players" : "/library"));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main style={{ maxWidth: 440 }}>
      <h2 className="display">{mode === "login" ? "Sign in" : "Create an account"}</h2>
      <div className="seg light" style={{ margin: "18px 0" }}>
        <button className={mode === "login" ? "on" : ""} onClick={() => setMode("login")}>Sign in</button>
        <button className={mode === "signup" ? "on" : ""} onClick={() => setMode("signup")}>New account</button>
      </div>
      <form onSubmit={submit} className="card">
        {mode === "signup" && (
          <>
            <div className="field">
              <label htmlFor="name">Name</label>
              <input id="name" className="input" value={form.name} onChange={set("name")} required />
            </div>
            <div className="field">
              <label htmlFor="role">I am a</label>
              <select id="role" className="input" value={form.role} onChange={set("role")}>
                <option value="player">Player: I film and review my own batting</option>
                <option value="coach">Coach: I review my players&apos; batting</option>
              </select>
            </div>
            {form.role === "player" && <div className="field">
              <label htmlFor="hand">Batting hand</label>
              <select id="hand" className="input" value={form.handedness} onChange={set("handedness")}>
                <option value="R">Right-handed</option>
                <option value="L">Left-handed</option>
              </select>
            </div>}
          </>
        )}
        <div className="field">
          <label htmlFor="email">Email</label>
          <input id="email" type="email" className="input" value={form.email} onChange={set("email")} required autoComplete="email" />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input id="password" type="password" className="input" value={form.password} onChange={set("password")} required minLength={8}
            autoComplete={mode === "login" ? "current-password" : "new-password"} />
        </div>
        {error && <p className="error">{error}</p>}
        <button className="btn" disabled={busy} style={{ width: "100%" }}>
          {busy ? "…" : mode === "login" ? "Sign in" : "Create account"}
        </button>
      </form>
      <p className="muted" style={{ marginTop: 24 }}>Just looking?</p>
      <DemoButton label="Try the demo account" />
    </main>
  );
}
