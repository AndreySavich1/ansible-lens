import { createFileRoute } from "@tanstack/react-router";

const DEFAULT_API_ORIGIN = "http://127.0.0.1:8000";

function apiOrigin() {
  return (process.env["API_ORIGIN"] || DEFAULT_API_ORIGIN).replace(/\/$/, "");
}

async function proxyApiRequest({ request }: { request: Request }) {
  const incomingUrl = new URL(request.url);
  const upstreamUrl = new URL(`${incomingUrl.pathname}${incomingUrl.search}`, apiOrigin());
  const headers = new Headers(request.headers);

  headers.delete("host");
  headers.delete("content-length");
  headers.set("x-forwarded-host", incomingUrl.host);
  headers.set("x-forwarded-proto", incomingUrl.protocol.slice(0, -1));

  try {
    const init: RequestInit = {
      method: request.method,
      headers,
      redirect: "manual",
    };
    if (request.method !== "GET" && request.method !== "HEAD") {
      init.body = await request.arrayBuffer();
    }
    return await fetch(upstreamUrl, init);
  } catch (error) {
    console.error(`Ansible Lens API is unreachable at ${upstreamUrl.origin}`, error);
    return Response.json(
      { detail: "Ansible Lens API is unavailable" },
      { status: 503, headers: { "cache-control": "no-store" } },
    );
  }
}

export const Route = createFileRoute("/api/$")({
  server: {
    handlers: {
      GET: proxyApiRequest,
      POST: proxyApiRequest,
      PUT: proxyApiRequest,
      PATCH: proxyApiRequest,
      DELETE: proxyApiRequest,
    },
  },
});
