"use client";

import { LibraryView } from "@/components/LibraryView";
import { useRequireAuth } from "@/lib/useAuth";

export default function Library() {
  const user = useRequireAuth();
  return user ? <LibraryView user={user} /> : null;
}
