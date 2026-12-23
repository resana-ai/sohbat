import { api } from "@/lib/api/client";
import { scorecardPage } from "@/lib/published-kits";

export async function GET(request: Request) {
  const params = new URL(request.url).searchParams;
  const query: Record<string, string> = {};
  for (const key of ["q", "version", "status", "cursor"]) {
    const value = params.get(key);
    if (value) query[key] = value;
  }
  const headers = { "Cache-Control": "private, no-store" };
  try {
    const { data, response } = await scorecardPage(await api(), query);
    if (!response.ok) return Response.json(null, { status: response.status, headers });
    if (!data || !Array.isArray(data.items)) return Response.json(null, { status: 502, headers });
    return Response.json(data, { headers });
  } catch {
    return Response.json(null, { status: 503, headers });
  }
}
