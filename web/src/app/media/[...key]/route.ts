import { issueSignedToken, presignUrl } from "@vercel/blob";
import { NextResponse } from "next/server";
import { checkSigned } from "@/lib/signing";

/**
 * Private video playback. The API signs /media/blob/<pathname>; this checks the signature
 * and redirects to a Blob URL that stops working after a few minutes.
 */
export async function GET(request: Request, ctx: { params: Promise<{ key: string[] }> }) {
  const key = (await ctx.params).key.map(decodeURIComponent).join("/");
  const q = new URL(request.url).searchParams;
  if (!key.startsWith("blob/") || !checkSigned(`/media/${key}`, Number(q.get("exp")), q.get("sig") ?? "", "media")) {
    return new NextResponse("Not found", { status: 404 });
  }
  const pathname = key.slice("blob/".length);
  const validUntil = Date.now() + 10 * 60 * 1000;
  const token = await issueSignedToken({ pathname, operations: ["get"], validUntil });
  const { presignedUrl } = await presignUrl(token, { operation: "get", pathname, access: "private" });
  return NextResponse.redirect(presignedUrl, { status: 302, headers: { "Cache-Control": "private, max-age=300" } });
}
