import { NextResponse } from "next/server";
import { buildFlatConcepts, toTurtle } from "@/lib/ontology-export";

export const runtime = "nodejs";

export async function GET() {
  const body = toTurtle(buildFlatConcepts());
  return new NextResponse(body, {
    headers: {
      "Content-Type": "text/turtle",
      "Content-Disposition": 'attachment; filename="helix-ontology.ttl"',
    },
  });
}
