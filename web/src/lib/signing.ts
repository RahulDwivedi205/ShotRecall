import "server-only";
import { createHash, createHmac, timingSafeEqual } from "node:crypto";

/**
 * Checks signatures made by the API (api/shotrecall_api/security.py `sign`):
 * HMAC-SHA256 of "path|exp" under sha256(secret + ":" + purpose), base64url.
 * Needs SHOTRECALL_SECRET_KEY, the API's secret, in this project's server env.
 */
export function checkSigned(path: string, exp: number, sig: string, purpose: string): boolean {
  const secret = process.env.SHOTRECALL_SECRET_KEY;
  if (!secret || !Number.isFinite(exp) || exp < Date.now() / 1000) return false;
  const key = createHash("sha256").update(`${secret}:${purpose}`).digest();
  const want = Buffer.from(createHmac("sha256", key).update(`${path}|${exp}`).digest("base64url"));
  const got = Buffer.from(sig);
  return got.length === want.length && timingSafeEqual(got, want);
}
