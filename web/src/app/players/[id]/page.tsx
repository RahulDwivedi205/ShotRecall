"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { LibraryView, type Player } from "@/components/LibraryView";
import { api } from "@/lib/api";
import { useRequireAuth } from "@/lib/useAuth";

export default function PlayerLibrary() {
  const { id } = useParams<{ id: string }>();
  const user = useRequireAuth();
  const [player, setPlayer] = useState<Player | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (user) api<Player>(`/coach/players/${id}`).then(setPlayer).catch((e) => setError((e as Error).message));
  }, [user, id]);

  if (error) return <main><p className="error">{error}</p></main>;
  return user && player ? <LibraryView key={player.id} user={user} player={player} /> : null;
}
