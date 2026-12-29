"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { CompareView } from "@/components/CompareView";
import { SharePanel } from "@/components/SharePanel";
import { api, track } from "@/lib/api";
import { useRequireAuth } from "@/lib/useAuth";
import type { Comparison } from "@/lib/types";

export default function ComparePage() {
  const { id } = useParams<{ id: string }>();
  const user = useRequireAuth();
  const [cmp, setCmp] = useState<Comparison | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    api<Comparison>(`/comparisons/${id}`)
      .then((c) => { setCmp(c); track("comparison_opened", { comparison: id, query: c.query.id, at: Date.now() }); })
      .catch((e) => setError((e as Error).message));
  }, [user, id]);

  if (!user) return null;
  return (
    <main>
      <p className="kicker">
        {user.role === "coach" && cmp?.owner_id ? <Link href={`/players/${cmp.owner_id}`}>Player library</Link> : <Link href="/library">Library</Link>} / {cmp ? <Link href={`/clips/${cmp.query.id}`}>{cmp.query.title}</Link> : "…"} / Compare
      </p>
      <h2 className="display" style={{ marginBottom: 20 }}>
        {cmp ? `${cmp.query.title} vs ${cmp.match.title}` : "Compare"}
      </h2>
      {error && <p className="error">{error}</p>}
      {cmp && (
        <>
          <CompareView initial={cmp} />
          {cmp.is_owner !== false ? (
            <section className="section">
              <SharePanel comparisonId={cmp.id} hasVideo={Boolean(cmp.query.video_url && cmp.match.video_url)} />
            </section>
          ) : (
            <p className="muted section">Notes you pin here appear in the batter&apos;s library. Only the batter can share review links.</p>
          )}
        </>
      )}
    </main>
  );
}
