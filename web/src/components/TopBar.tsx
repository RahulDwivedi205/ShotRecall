"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { currentUser, signOut } from "@/lib/api";
import type { User } from "@/lib/types";

export function TopBar() {
  const path = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => setUser(currentUser()), [path]);
  if (path?.startsWith("/r/")) {
    return (
      <header className="topbar">
        <span className="brand"><span className="brand-mark">///</span> SHOTRECALL</span>
        <span className="kicker">Read-only review</span>
      </header>
    );
  }
  const link = (href: string, label: string) => (
    <Link href={href} className={path?.startsWith(href) ? "active" : ""}>{label}</Link>
  );
  return (
    <header className="topbar">
      <Link href="/" className="brand"><span className="brand-mark">///</span> SHOTRECALL</Link>
      <nav className="nav">
        {user && (user.role === "coach" ? link("/players", "Players") : link("/library", "Library"))}
        {user && link("/pilot", "Pilot")}
        {link("/evaluation", "Evaluation")}
        {user ? (
          <button
            className="btn ghost small"
            onClick={() => { signOut(); setUser(null); router.push("/"); }}
          >
            Sign out {user.name.split(" ")[0]}
          </button>
        ) : (
          link("/login", "Sign in")
        )}
      </nav>
    </header>
  );
}
