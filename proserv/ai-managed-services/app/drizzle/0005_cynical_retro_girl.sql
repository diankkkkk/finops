ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "cost_per_ticket_usd" double precision;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "incidents_30d" integer;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "backlog_trend_now" integer;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "backlog_trend_base" integer;--> statement-breakpoint
ALTER TABLE "app"."client_scorecard" ADD COLUMN IF NOT EXISTS "backlog_trend_weeks" integer;