import { NextResponse } from "next/server";
import { buildFlatConcepts, toJsonLd } from "@/lib/ontology-export";

export const runtime = "nodejs";

export async function GET() {
  const body = toJsonLd(buildFlatConcepts());
  return new NextResponse(body, {
    headers: {
      "Content-Type": "application/ld+json",
      "Content-Disposition": 'attachment; filename="helix-ontology.jsonld"',
    },
  });
}
