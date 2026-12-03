import { createFileRoute, redirect } from "@tanstack/react-router";

export const Route = createFileRoute("/_app/case-types/$caseType/cases/")({
  beforeLoad: () => {
    throw redirect({ to: "/case-types" });
  },
});
