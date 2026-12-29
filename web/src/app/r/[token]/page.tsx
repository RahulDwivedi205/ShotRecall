"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { CompareView } from "@/components/CompareView";
import { api } from "@/lib/api";
import type { Comparison } from "@/lib/types";

/** What a coach or teammate sees: one comparison and its notes, read only. */
export default function ReviewPage() {
  const { token } = useParams<{ token: string }>();
  const [cmp, setCmp] = useState<Comparison | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Comparison>(`/review/${token}`, { auth: false }).then(setCmp).catch((e) => setError((e as Error).message));
  }, [token]);

  return (
    <main>
      <p className="kicker">Shared for review{cmp?.expires_at && ` · link expires ${new Date(cmp.expires_at).toLocaleDateString()}`}</p>
      <h2 className="display" style={{ marginBottom: 20 }}>{cmp ? `${cmp.query.title} vs ${cmp.match.title}` : "Review"}</h2>
      {error && <p className="error">{error}</p>}
      {cmp && <CompareView initial={cmp} readOnly reviewToken={token} />}
    </main>
  );
}
