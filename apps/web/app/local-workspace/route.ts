export async function POST(request: Request) {
  const key = process.env.PB_LOCAL_KEY;
  const origin =
    process.env.PB_PUBLIC_ORIGIN?.replace(/\/$/, "") || "http://localhost:3000";
  const expectedHost = new URL(origin).host;
  const apiOrigin =
    process.env.PROJECTBRAIN_API_ORIGIN?.replace(/\/$/, "") ||
    "http://127.0.0.1:8000";
  if (
    process.env.NODE_ENV !== "development" ||
    process.env.NEXT_PUBLIC_PB_LOCAL !== "1" ||
    !key ||
    !/^[a-f0-9]{64}$/.test(key)
  ) {
    return new Response("Local profile disabled", { status: 404 });
  }
  if (
    request.headers.get("origin") !== origin ||
    request.headers.get("host") !== expectedHost
  )
    return new Response("Open ProjectBrain at " + origin, {
      status: 403,
    });
  const api = await fetch(apiOrigin + "/auth/local", {
    method: "POST",
    redirect: "manual",
    signal: AbortSignal.timeout(10000),
    cache: "no-store",
    headers: { origin, "X-PB-Local-Key": key },
  }).catch(() => null);
  const session = api?.headers
    .getSetCookie()
    .find((value) => value.startsWith("pb_session="));
  if (api?.status !== 303 || !session)
    return new Response(null, {
      status: 303,
      headers: {
        location: origin + "/signin?local=unavailable",
        "Cache-Control": "no-store",
      },
    });
  return new Response(null, {
    status: 303,
    headers: {
      location: origin + "/workspace",
      "Set-Cookie": session,
      "Cache-Control": "no-store",
    },
  });
}
