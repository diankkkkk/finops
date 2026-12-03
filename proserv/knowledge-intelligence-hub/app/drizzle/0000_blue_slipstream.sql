CREATE SCHEMA "app";
--> statement-breakpoint
CREATE TABLE "app"."access_requests" (
	"id" text PRIMARY KEY NOT NULL,
	"asset_id" text,
	"requester_id" text,
	"owner_partner_id" text,
	"status" text DEFAULT 'pending' NOT NULL,
	"requested_date" date,
	"decided_date" date,
	"ai_audit_trail" jsonb DEFAULT '[]'::jsonb NOT NULL
);
--> statement-breakpoint
CREATE TABLE "app"."asset_lifecycle" (
	"asset_id" text PRIMARY KEY NOT NULL,
	"title" text,
	"practice" text,
	"content_type" text,
	"lifecycle_state" text,
	"freshness_score" double precision,
	"is_stale" boolean,
	"retirement_flag" boolean,
	"dedup_cluster_id" text,
	"is_canonical" boolean,
	"reuse_count" integer,
	"last_reviewed_date" date,
	"owner_partner_id" text,
	"owner_partner_name" text,
	"confidentiality_tier" integer,
	"ai_audit_trail" jsonb DEFAULT '[]'::jsonb NOT NULL
);
--> statement-breakpoint
CREATE TABLE "app"."assets" (
	"id" text PRIMARY KEY NOT NULL,
	"title" text NOT NULL,
	"content_type" text,
	"format" text,
	"practice" text,
	"industry" text,
	"geography" text,
	"confidentiality_tier" integer,
	"source_system" text,
	"native_file_type" text,
	"preview_uri" text,
	"before_preview_uri" text,
	"after_preview_uri" text,
	"owner_partner_id" text,
	"engagement_name" text,
	"author_name" text,
	"created_date" date,
	"reuse_count" integer,
	"freshness_score" double precision,
	"lifecycle_state" text DEFAULT 'in_sanitization' NOT NULL,
	"sanitized" boolean DEFAULT false NOT NULL,
	"cleared_by" text,
	"cleared_at" timestamp with time zone,
	"detected_entities" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"redaction_box_coords" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"count_client_name" integer,
	"count_person_pii" integer,
	"count_financials" integer,
	"count_project_codename" integer,
	"emails" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"ai_audit_trail" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL,
	"updated_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE TABLE "app"."conversations" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"user_email" text NOT NULL,
	"title" text NOT NULL,
	"kind" text DEFAULT 'default' NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL,
	"updated_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE TABLE "app"."feedback" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"message_id" uuid NOT NULL,
	"user_email" text NOT NULL,
	"value" text NOT NULL,
	"rationale" text,
	"trace_id" text,
	"mlflow_assessment_id" text,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE TABLE "app"."messages" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"conversation_id" uuid NOT NULL,
	"role" text NOT NULL,
	"content" text NOT NULL,
	"position" integer NOT NULL,
	"trace_id" text,
	"thinking" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"error" text,
	"canceled" boolean DEFAULT false NOT NULL,
	"created_at" timestamp with time zone DEFAULT now() NOT NULL
);
--> statement-breakpoint
CREATE TABLE "app"."people" (
	"id" text PRIMARY KEY NOT NULL,
	"name" text NOT NULL,
	"role" text,
	"practice" text,
	"geography" text,
	"entitlement_practices" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"entitlement_max_tier" integer
);
--> statement-breakpoint
CREATE TABLE "app"."sanitization_triage" (
	"asset_id" text PRIMARY KEY NOT NULL,
	"predicted_route" text NOT NULL,
	"route_confidence" double precision,
	"tier" integer,
	"entity_count" integer,
	"predicted_at" timestamp with time zone
);
--> statement-breakpoint
ALTER TABLE "app"."feedback" ADD CONSTRAINT "feedback_message_id_messages_id_fk" FOREIGN KEY ("message_id") REFERENCES "app"."messages"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
ALTER TABLE "app"."messages" ADD CONSTRAINT "messages_conversation_id_conversations_id_fk" FOREIGN KEY ("conversation_id") REFERENCES "app"."conversations"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE INDEX "access_requests_status_idx" ON "app"."access_requests" USING btree ("status");--> statement-breakpoint
CREATE INDEX "asset_lifecycle_dedup_idx" ON "app"."asset_lifecycle" USING btree ("dedup_cluster_id");--> statement-breakpoint
CREATE INDEX "assets_lifecycle_idx" ON "app"."assets" USING btree ("lifecycle_state","confidentiality_tier");--> statement-breakpoint
CREATE INDEX "assets_practice_idx" ON "app"."assets" USING btree ("practice");--> statement-breakpoint
CREATE INDEX "conversations_user_idx" ON "app"."conversations" USING btree ("user_email","updated_at");--> statement-breakpoint
CREATE INDEX "conversations_kind_idx" ON "app"."conversations" USING btree ("user_email","kind");--> statement-breakpoint
CREATE INDEX "feedback_message_idx" ON "app"."feedback" USING btree ("message_id");--> statement-breakpoint
CREATE UNIQUE INDEX "messages_convo_pos_uq" ON "app"."messages" USING btree ("conversation_id","position");--> statement-breakpoint
CREATE INDEX "triage_route_idx" ON "app"."sanitization_triage" USING btree ("predicted_route");