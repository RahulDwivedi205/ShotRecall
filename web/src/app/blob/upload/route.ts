import { handleUpload, type HandleUploadBody } from "@vercel/blob/client";
import { NextResponse } from "next/server";
import { checkSigned } from "@/lib/signing";

/** Hands out a one-file Blob upload token, but only for a path the API signed for this clip. */
export async function POST(request: Request) {
  const body = (await request.json()) as HandleUploadBody;
  try {
    const result = await handleUpload({
      body,
      request,
      onBeforeGenerateToken: async (pathname, clientPayload) => {
        const p = JSON.parse(clientPayload ?? "{}") as { exp?: number; sig?: string; max_bytes?: number };
        if (!p.exp || !p.sig || !checkSigned(`/blob/upload/${pathname}`, p.exp, p.sig, "upload")) {
          throw new Error("This upload link has expired. Start the upload again.");
        }
        return {
          allowedContentTypes: ["video/*"],
          maximumSizeInBytes: Math.min(p.max_bytes ?? 200 * 1024 * 1024, 500 * 1024 * 1024),
          addRandomSuffix: false,
          allowOverwrite: true, // a retried upload replaces the half-finished one
          validUntil: p.exp * 1000,
        };
      },
    });
    return NextResponse.json(result);
  } catch (e) {
    return NextResponse.json({ error: (e as Error).message }, { status: 400 });
  }
}
