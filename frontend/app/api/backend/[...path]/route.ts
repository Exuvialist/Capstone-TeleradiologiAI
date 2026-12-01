import { cookies } from "next/headers";
import { NextRequest, NextResponse } from "next/server";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

async function forward(req: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const store = await cookies();
  const token = store.get("access_token")?.value;

  const search = req.nextUrl.search;
  // Pertahankan trailing slash untuk root collection seperti /examinations/ dan /drafts/
  const joined = path.join("/");
  const needsSlash = joined === "examinations" || joined === "drafts";
  const targetUrl = `${BACKEND_URL}/api/v1/${joined}${needsSlash ? "/" : ""}${search}`;

  const headers = new Headers();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const contentType = req.headers.get("content-type");
  if (contentType) headers.set("Content-Type", contentType);

  const hasBody = req.method !== "GET" && req.method !== "HEAD";
  const body = hasBody ? await req.arrayBuffer() : undefined;

  try {
    const upstream = await fetch(targetUrl, {
      method: req.method,
      headers,
      body,
      redirect: "follow",
    });

    if (upstream.status === 204) {
      return new NextResponse(null, { status: 204 });
    }

    const resType = upstream.headers.get("content-type") ?? "application/json";
    const text = await upstream.text();
    return new NextResponse(text, {
      status: upstream.status,
      headers: { "Content-Type": resType },
    });
  } catch (err) {
    return NextResponse.json(
      { detail: `Gagal menghubungi server backend: ${err instanceof Error ? err.message : String(err)}` },
      { status: 502 }
    );
  }
}

export const GET = forward;
export const POST = forward;
export const PUT = forward;
export const PATCH = forward;
export const DELETE = forward;
