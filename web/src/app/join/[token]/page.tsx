"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, currentUser, getToken } from "@/lib/api";
import type { User } from "@/lib/types";

/** A player opens their coach's invite link here and decides. */
export default function Join() {
  const { token } = useParams<{ token: string }>();
  const router = useRouter();
  const [invite, setInvite] = useState<{ coach: string } | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setUser(getToken() ? currentUser() : null);
    api<{ coach: string }>(`/invites/${token}`, { auth: false }).then(setInvite).catch((e) => setError((e as Error).message));
  }, [token]);

  async function accept() {
    setBusy(true);
    try {
      await api(`/invites/${token}/accept`, { method: "POST" });
      router.push("/library");
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  const next = encodeURIComponent(`/join/${token}`);
  return (
    <main style={{ maxWidth: 560 }}>
      <p className="kicker">Coach invite</p>
      {error && <p className="error">{error}</p>}
      {invite && (
        <>
          <h2 className="display">{invite.coach} wants to coach you</h2>
          <div className="card" style={{ marginTop: 18 }}>
            <p style={{ marginTop: 0 }}>If you accept, {invite.coach} can:</p>
            <ul>
              <li>watch your clips and search your past sessions</li>
              <li>compare two of your swings and pin notes you&apos;ll see in your library</li>
              <li>upload clips they film of you into your library</li>
            </ul>
            <p>They can&apos;t delete your clips or share them. You can remove them any time from your library.</p>
            {user ? (
              <div className="btn-row">
                <button className="btn lime" onClick={accept} disabled={busy}>{busy ? "…" : `Accept as ${user.name}`}</button>
                <Link className="btn ghost" href="/library">Not now</Link>
              </div>
            ) : (
              <div className="btn-row">
                <Link className="btn lime" href={`/login?mode=signup&next=${next}`}>Create a player account</Link>
                <Link className="btn ghost" href={`/login?next=${next}`}>I have an account</Link>
              </div>
            )}
          </div>
        </>
      )}
    </main>
  );
}
