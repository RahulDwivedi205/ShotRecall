"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { currentUser, getToken } from "./api";
import type { User } from "./types";

/** Redirect to sign-in when there is no session; returns the user once known. */
export function useRequireAuth(): User | null {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  useEffect(() => {
    if (!getToken()) router.replace("/login");
    else setUser(currentUser());
  }, [router]);
  return user;
}
