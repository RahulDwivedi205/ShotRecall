import { del } from "@vercel/blob";
import { NextResponse } from "next/server";
import { checkSigned } from "@/lib/signing";

/** Called by the API when a clip is deleted: removes its video from Blob storage. */
export async function POST(request: Request) {
  const { pathname, exp, sig } = (await request.json()) as { pathname: string; exp: number; sig: string };
  if (!pathname || !checkSigned(`/blob/delete/${pathname}`, exp, sig, "delete")) {
    return NextResponse.json({ error: "bad signature" }, { status: 403 });
  }
  await del(pathname);
  return new NextResponse(null, { status: 204 });
}
