import { useQuery, useSuspenseQuery, useMutation } from "@tanstack/react-query";
import type { UseQueryOptions, UseSuspenseQueryOptions, UseMutationOptions } from "@tanstack/react-query";
export class ApiError extends Error {
    status: number;
    statusText: string;
    body: unknown;
    constructor(status: number, statusText: string, body: unknown){
        super(`HTTP ${status}: ${statusText}`);
        this.name = "ApiError";
        this.status = status;
        this.statusText = statusText;
        this.body = body;
    }
}
export interface AiRecommendationOut {
    action: string;
    latency_ms?: number;
    model?: string;
    reasoning?: string;
    source?: "fmapi" | "fmapi_raw" | "fallback";
    urgency?: "low" | "medium" | "high";
    why_vs_plan?: string;
}
export interface AsOfOut {
    as_of_date: string;
    current_period_label: string;
    fiscal_period: string;
    fiscal_year: string;
    week_start: string;
}
export interface AssetOut {
    description?: string;
    name: string;
    type: "table" | "view" | "metric_view" | "genie" | "model" | "agent" | "pipeline";
    url: string;
}
export interface AssumptionCreate {
    category: "Macro" | "Treasury" | "Portfolio" | "Loss" | "Marketing";
    contributor_team: "Marketing" | "Treasury" | "Product" | "FP&A" | "Risk";
    lob: string;
    metric_name: string;
    period_label: string;
    rationale: string;
    submitted_by: string;
    unit: string;
    value_num: number;
}
export interface AssumptionOut {
    ai_recommended_action?: string | null;
    category?: "Macro" | "Treasury" | "Portfolio" | "Loss" | "Marketing";
    contributor_team: "Marketing" | "Treasury" | "Product" | "FP&A" | "Risk";
    forecast_value_num?: number | null;
    id: string;
    lob: string;
    locked: boolean;
    locked_at?: string | null;
    locked_by?: string | null;
    metric_name: string;
    period_label: string;
    plan_value_num?: number | null;
    rationale: string;
    submitted_at: string;
    submitted_by: string;
    unit: string;
    value_num: number;
    variance_why_forecast?: string | null;
    variance_why_plan?: string | null;
}
export interface BridgeInsightRequest {
    actual_value: number;
    ai_recommendation?: string;
    assumed_value: number;
    category: string;
    lob?: string;
    metric_name: string;
    ni_impact_usd?: number;
    period_label?: string;
    unit?: string;
    variance_comment?: string;
    variance_pct?: number;
}
export interface BridgeInsightResponse {
    insight: string;
    latency_ms?: number;
    model?: string;
    source?: "agent" | "fmapi" | "fallback";
}
export interface BridgeStepOut {
    contribution_usd: number;
    display_order?: number;
    driver_detail?: string;
    step_kind: "baseline" | "delta" | "final";
    step_label: string;
}
export interface BridgeTalkTrackRequest {
    kpi: string;
    steps: BridgeStepOut[];
}
export interface BridgeTalkTrackResponse {
    latency_ms?: number;
    model?: string;
    source?: "fmapi" | "fallback";
    talk_track: string;
}
export interface ChannelAlertOut {
    body: string;
    channel?: string;
    recommended_action: string;
    rule_id?: string;
    rule_threshold?: string;
    severity: "critical" | "warning" | "watch";
    sort_order: number;
    title: string;
}
export interface ChannelFunnelOut {
    active_accounts: number;
    app_to_book_pct: number;
    applications: number;
    book_to_active_pct: number;
    booked_accounts: number;
    channel: string;
    cpa_actual_usd: number;
    cpa_plan_usd: number;
    new_account_spend_usd: number;
    week_start: string;
}
export interface ChannelRecRequest {
    body: string;
    canned_action?: string;
    channel: string;
    rule_id?: string;
    rule_threshold?: string;
    severity: "critical" | "warning" | "watch";
    title: string;
}
export interface ChannelRecResponse {
    action: string;
    latency_ms?: number;
    model?: string;
    source?: "agent" | "fmapi" | "fallback";
}
export interface CommitteeChatRequest {
    context?: string;
    message: string;
}
export interface CommitteeChatResponse {
    answer: string;
    latency_ms?: number;
    model?: string;
    source?: "fmapi" | "fallback";
}
export interface ComplexValue {
    display?: string | null;
    primary?: boolean | null;
    ref?: string | null;
    type?: string | null;
    value?: string | null;
}
export interface DashboardSummaryOut {
    assumption_total: number;
    assumptions_locked: number;
    assumptions_open: number;
    metrics_critical: number;
    metrics_on_track: number;
    metrics_soft: number;
}
export interface ForecastKpiOut {
    as_of_date: string;
    delta_pct: number;
    display_order: number;
    forecast_usd?: number;
    kpi_name: string;
    plan_usd: number;
    value_usd: number;
    variance_why?: string;
}
export interface ForecastKpiRow {
    delta_pct?: number;
    fallback_why?: string;
    forecast_usd?: number;
    kpi_name: string;
    plan_usd: number;
    value_usd: number;
}
export interface ForecastRecomputeBody {
    overrides?: Record<string, number>;
}
export interface ForecastWhyRequest {
    rows: ForecastKpiRow[];
}
export interface ForecastWhyResponse {
    insights: Record<string, string>;
    latency_ms?: number;
    model?: string;
    source?: "fmapi" | "fallback";
}
export interface GenieChatRequest {
    conversation_id?: string | null;
    message: string;
}
export interface GenieChatResponse {
    answer: string;
    conversation_id: string;
    error?: string;
    latency_ms?: number;
    message_id: string;
    status: string;
}
export interface HTTPValidationError {
    detail?: ValidationError[];
}
export interface InteractionLogOut {
    actor_name?: string;
    assumption_id: string;
    event_id: string;
    event_type: "assumption_created" | "assumption_locked" | "assumption_unlocked";
    occurred_at: string;
    payload?: Record<string, unknown>;
}
export interface KeyAssumptionBridgeOut {
    actual_value: number;
    ai_recommendation?: string;
    assumed_value: number;
    category: "Macro" | "Treasury" | "Portfolio" | "Loss" | "Marketing";
    lob: string;
    metric_name: string;
    monthly_trend?: MonthlyTrendPoint[];
    ni_impact_usd: number;
    period_label: string;
    recommended_action?: string;
    unit: string;
    variance_comment?: string;
    variance_pct: number;
}
export interface LockBody {
    actor_name?: string;
}
export interface MonthlyTrendPoint {
    actual_value: number;
    month_label: string;
}
export interface Name {
    family_name?: string | null;
    given_name?: string | null;
}
export interface PerformanceExecSummaryRequest {
    kpis: Record<string, unknown>[];
    period_label: string;
}
export interface PerformanceExecSummaryResponse {
    latency_ms?: number;
    model?: string;
    source?: "fmapi" | "fallback";
    summary: string;
}
export interface PerformanceMetricOut {
    actual_value: number;
    ai_recommendation?: string;
    downstream_impacts: string[];
    forecast_value: number;
    lob: string;
    metric_name: string;
    period_label: string;
    recommended_action?: string;
    status: "on_track" | "soft" | "critical";
    unit: string;
    variance_pct: number;
    velocity_note: string;
}
export interface PnlLineOut {
    actual_usd: number;
    ai_insight_why?: string;
    display_order: number;
    forecast_usd?: number;
    kind?: "row" | "section_header" | "subtotal";
    line_item: string;
    lob: string;
    period_label: string;
    plan_annual_usd?: number;
    plan_usd: number;
    variance_pct: number;
}
export interface User {
    active?: boolean | null;
    display_name?: string | null;
    emails?: ComplexValue[] | null;
    entitlements?: ComplexValue[] | null;
    external_id?: string | null;
    groups?: ComplexValue[] | null;
    id?: string | null;
    name?: Name | null;
    roles?: ComplexValue[] | null;
    schemas?: UserSchema[] | null;
    user_name?: string | null;
}
export const UserSchema = {
    "urn:ietf:params:scim:schemas:core:2.0:User": "urn:ietf:params:scim:schemas:core:2.0:User",
    "urn:ietf:params:scim:schemas:extension:workspace:2.0:User": "urn:ietf:params:scim:schemas:extension:workspace:2.0:User"
} as const;
export type UserSchema = typeof UserSchema[keyof typeof UserSchema];
export interface ValidationError {
    ctx?: Record<string, unknown>;
    input?: unknown;
    loc: (string | number)[];
    msg: string;
    type: string;
}
export interface VersionOut {
    version: string;
}
export interface CurrentUserParams {
    "X-Forwarded-Host"?: string | null;
    "X-Forwarded-Preferred-Username"?: string | null;
    "X-Forwarded-User"?: string | null;
    "X-Forwarded-Email"?: string | null;
    "X-Request-Id"?: string | null;
    "X-Forwarded-Access-Token"?: string | null;
}
export const currentUser = async (params?: CurrentUserParams, options?: RequestInit): Promise<{
    data: User;
}> =>{
    const res = await fetch("/api/current-user", {
        ...options,
        method: "GET",
        headers: {
            ...(params?.["X-Forwarded-Host"] != null && {
                "X-Forwarded-Host": params["X-Forwarded-Host"]
            }),
            ...(params?.["X-Forwarded-Preferred-Username"] != null && {
                "X-Forwarded-Preferred-Username": params["X-Forwarded-Preferred-Username"]
            }),
            ...(params?.["X-Forwarded-User"] != null && {
                "X-Forwarded-User": params["X-Forwarded-User"]
            }),
            ...(params?.["X-Forwarded-Email"] != null && {
                "X-Forwarded-Email": params["X-Forwarded-Email"]
            }),
            ...(params?.["X-Request-Id"] != null && {
                "X-Request-Id": params["X-Request-Id"]
            }),
            ...(params?.["X-Forwarded-Access-Token"] != null && {
                "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"]
            }),
            ...options?.headers
        }
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const currentUserKey = (params?: CurrentUserParams)=>{
    return [
        "/api/current-user",
        params
    ] as const;
};
export function useCurrentUser<TData = {
    data: User;
}>(options?: {
    params?: CurrentUserParams;
    query?: Omit<UseQueryOptions<{
        data: User;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: currentUserKey(options?.params),
        queryFn: ()=>currentUser(options?.params),
        ...options?.query
    });
}
export function useCurrentUserSuspense<TData = {
    data: User;
}>(options?: {
    params?: CurrentUserParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: User;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: currentUserKey(options?.params),
        queryFn: ()=>currentUser(options?.params),
        ...options?.query
    });
}
export const bridgeInsight = async (data: BridgeInsightRequest, options?: RequestInit): Promise<{
    data: BridgeInsightResponse;
}> =>{
    const res = await fetch("/api/fpa/ai/bridge-insight", {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useBridgeInsight(options?: {
    mutation?: UseMutationOptions<{
        data: BridgeInsightResponse;
    }, ApiError, BridgeInsightRequest>;
}) {
    return useMutation({
        mutationFn: (data)=>bridgeInsight(data),
        ...options?.mutation
    });
}
export const aiBridgeTalkTrack = async (data: BridgeTalkTrackRequest, options?: RequestInit): Promise<{
    data: BridgeTalkTrackResponse;
}> =>{
    const res = await fetch("/api/fpa/ai/bridge-talk-track", {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useAiBridgeTalkTrack(options?: {
    mutation?: UseMutationOptions<{
        data: BridgeTalkTrackResponse;
    }, ApiError, BridgeTalkTrackRequest>;
}) {
    return useMutation({
        mutationFn: (data)=>aiBridgeTalkTrack(data),
        ...options?.mutation
    });
}
export const channelRec = async (data: ChannelRecRequest, options?: RequestInit): Promise<{
    data: ChannelRecResponse;
}> =>{
    const res = await fetch("/api/fpa/ai/channel-rec", {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useChannelRec(options?: {
    mutation?: UseMutationOptions<{
        data: ChannelRecResponse;
    }, ApiError, ChannelRecRequest>;
}) {
    return useMutation({
        mutationFn: (data)=>channelRec(data),
        ...options?.mutation
    });
}
export const aiCommitteeChat = async (data: CommitteeChatRequest, options?: RequestInit): Promise<{
    data: CommitteeChatResponse;
}> =>{
    const res = await fetch("/api/fpa/ai/committee-chat", {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useAiCommitteeChat(options?: {
    mutation?: UseMutationOptions<{
        data: CommitteeChatResponse;
    }, ApiError, CommitteeChatRequest>;
}) {
    return useMutation({
        mutationFn: (data)=>aiCommitteeChat(data),
        ...options?.mutation
    });
}
export const aiForecastWhy = async (data: ForecastWhyRequest, options?: RequestInit): Promise<{
    data: ForecastWhyResponse;
}> =>{
    const res = await fetch("/api/fpa/ai/forecast-why", {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useAiForecastWhy(options?: {
    mutation?: UseMutationOptions<{
        data: ForecastWhyResponse;
    }, ApiError, ForecastWhyRequest>;
}) {
    return useMutation({
        mutationFn: (data)=>aiForecastWhy(data),
        ...options?.mutation
    });
}
export const aiGenieChat = async (data: GenieChatRequest, options?: RequestInit): Promise<{
    data: GenieChatResponse;
}> =>{
    const res = await fetch("/api/fpa/ai/genie-chat", {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useAiGenieChat(options?: {
    mutation?: UseMutationOptions<{
        data: GenieChatResponse;
    }, ApiError, GenieChatRequest>;
}) {
    return useMutation({
        mutationFn: (data)=>aiGenieChat(data),
        ...options?.mutation
    });
}
export const aiPerformanceExecSummary = async (data: PerformanceExecSummaryRequest, options?: RequestInit): Promise<{
    data: PerformanceExecSummaryResponse;
}> =>{
    const res = await fetch("/api/fpa/ai/performance-exec-summary", {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useAiPerformanceExecSummary(options?: {
    mutation?: UseMutationOptions<{
        data: PerformanceExecSummaryResponse;
    }, ApiError, PerformanceExecSummaryRequest>;
}) {
    return useMutation({
        mutationFn: (data)=>aiPerformanceExecSummary(data),
        ...options?.mutation
    });
}
export interface AiRecommendActionParams {
    assumption_id: string;
}
export const aiRecommendAction = async (params: AiRecommendActionParams, options?: RequestInit): Promise<{
    data: AiRecommendationOut;
}> =>{
    const res = await fetch(`/api/fpa/ai/recommend-action/${params.assumption_id}`, {
        ...options,
        method: "POST"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useAiRecommendAction(options?: {
    mutation?: UseMutationOptions<{
        data: AiRecommendationOut;
    }, ApiError, {
        params: AiRecommendActionParams;
    }>;
}) {
    return useMutation({
        mutationFn: (vars)=>aiRecommendAction(vars.params),
        ...options?.mutation
    });
}
export const fpaAsOf = async (options?: RequestInit): Promise<{
    data: AsOfOut;
}> =>{
    const res = await fetch("/api/fpa/as-of", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const fpaAsOfKey = ()=>{
    return [
        "/api/fpa/as-of"
    ] as const;
};
export function useFpaAsOf<TData = {
    data: AsOfOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: AsOfOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: fpaAsOfKey(),
        queryFn: ()=>fpaAsOf(),
        ...options?.query
    });
}
export function useFpaAsOfSuspense<TData = {
    data: AsOfOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: AsOfOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: fpaAsOfKey(),
        queryFn: ()=>fpaAsOf(),
        ...options?.query
    });
}
export const fpaAssetCatalog = async (options?: RequestInit): Promise<{
    data: Record<string, AssetOut[]>;
}> =>{
    const res = await fetch("/api/fpa/asset-catalog", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const fpaAssetCatalogKey = ()=>{
    return [
        "/api/fpa/asset-catalog"
    ] as const;
};
export function useFpaAssetCatalog<TData = {
    data: Record<string, AssetOut[]>;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: Record<string, AssetOut[]>;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: fpaAssetCatalogKey(),
        queryFn: ()=>fpaAssetCatalog(),
        ...options?.query
    });
}
export function useFpaAssetCatalogSuspense<TData = {
    data: Record<string, AssetOut[]>;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: Record<string, AssetOut[]>;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: fpaAssetCatalogKey(),
        queryFn: ()=>fpaAssetCatalog(),
        ...options?.query
    });
}
export interface ListAssumptionsParams {
    lob?: string | null;
    locked?: boolean | null;
    category?: "Macro" | "Treasury" | "Portfolio" | "Loss" | "Marketing" | null;
}
export const listAssumptions = async (params?: ListAssumptionsParams, options?: RequestInit): Promise<{
    data: AssumptionOut[];
}> =>{
    const searchParams = new URLSearchParams();
    if (params?.lob != null) searchParams.set("lob", String(params?.lob));
    if (params?.locked != null) searchParams.set("locked", String(params?.locked));
    if (params?.category != null) searchParams.set("category", String(params?.category));
    const queryString = searchParams.toString();
    const url = queryString ? `/api/fpa/assumptions?${queryString}` : "/api/fpa/assumptions";
    const res = await fetch(url, {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const listAssumptionsKey = (params?: ListAssumptionsParams)=>{
    return [
        "/api/fpa/assumptions",
        params
    ] as const;
};
export function useListAssumptions<TData = {
    data: AssumptionOut[];
}>(options?: {
    params?: ListAssumptionsParams;
    query?: Omit<UseQueryOptions<{
        data: AssumptionOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: listAssumptionsKey(options?.params),
        queryFn: ()=>listAssumptions(options?.params),
        ...options?.query
    });
}
export function useListAssumptionsSuspense<TData = {
    data: AssumptionOut[];
}>(options?: {
    params?: ListAssumptionsParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: AssumptionOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: listAssumptionsKey(options?.params),
        queryFn: ()=>listAssumptions(options?.params),
        ...options?.query
    });
}
export const createAssumption = async (data: AssumptionCreate, options?: RequestInit): Promise<{
    data: AssumptionOut;
}> =>{
    const res = await fetch("/api/fpa/assumptions", {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useCreateAssumption(options?: {
    mutation?: UseMutationOptions<{
        data: AssumptionOut;
    }, ApiError, AssumptionCreate>;
}) {
    return useMutation({
        mutationFn: (data)=>createAssumption(data),
        ...options?.mutation
    });
}
export interface LockAssumptionParams {
    assumption_id: string;
}
export const lockAssumption = async (params: LockAssumptionParams, data: LockBody, options?: RequestInit): Promise<{
    data: AssumptionOut;
}> =>{
    const res = await fetch(`/api/fpa/assumptions/${params.assumption_id}/lock`, {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useLockAssumption(options?: {
    mutation?: UseMutationOptions<{
        data: AssumptionOut;
    }, ApiError, {
        params: LockAssumptionParams;
        data: LockBody;
    }>;
}) {
    return useMutation({
        mutationFn: (vars)=>lockAssumption(vars.params, vars.data),
        ...options?.mutation
    });
}
export interface UnlockAssumptionParams {
    assumption_id: string;
}
export const unlockAssumption = async (params: UnlockAssumptionParams, options?: RequestInit): Promise<{
    data: AssumptionOut;
}> =>{
    const res = await fetch(`/api/fpa/assumptions/${params.assumption_id}/unlock`, {
        ...options,
        method: "POST"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useUnlockAssumption(options?: {
    mutation?: UseMutationOptions<{
        data: AssumptionOut;
    }, ApiError, {
        params: UnlockAssumptionParams;
    }>;
}) {
    return useMutation({
        mutationFn: (vars)=>unlockAssumption(vars.params),
        ...options?.mutation
    });
}
export interface BridgeWaterfallParams {
    kpi?: string;
}
export const bridgeWaterfall = async (params?: BridgeWaterfallParams, options?: RequestInit): Promise<{
    data: BridgeStepOut[];
}> =>{
    const searchParams = new URLSearchParams();
    if (params?.kpi != null) searchParams.set("kpi", String(params?.kpi));
    const queryString = searchParams.toString();
    const url = queryString ? `/api/fpa/bridge/waterfall?${queryString}` : "/api/fpa/bridge/waterfall";
    const res = await fetch(url, {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const bridgeWaterfallKey = (params?: BridgeWaterfallParams)=>{
    return [
        "/api/fpa/bridge/waterfall",
        params
    ] as const;
};
export function useBridgeWaterfall<TData = {
    data: BridgeStepOut[];
}>(options?: {
    params?: BridgeWaterfallParams;
    query?: Omit<UseQueryOptions<{
        data: BridgeStepOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: bridgeWaterfallKey(options?.params),
        queryFn: ()=>bridgeWaterfall(options?.params),
        ...options?.query
    });
}
export function useBridgeWaterfallSuspense<TData = {
    data: BridgeStepOut[];
}>(options?: {
    params?: BridgeWaterfallParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: BridgeStepOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: bridgeWaterfallKey(options?.params),
        queryFn: ()=>bridgeWaterfall(options?.params),
        ...options?.query
    });
}
export const listChannelAlerts = async (options?: RequestInit): Promise<{
    data: ChannelAlertOut[];
}> =>{
    const res = await fetch("/api/fpa/channel_alerts", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const listChannelAlertsKey = ()=>{
    return [
        "/api/fpa/channel_alerts"
    ] as const;
};
export function useListChannelAlerts<TData = {
    data: ChannelAlertOut[];
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: ChannelAlertOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: listChannelAlertsKey(),
        queryFn: ()=>listChannelAlerts(),
        ...options?.query
    });
}
export function useListChannelAlertsSuspense<TData = {
    data: ChannelAlertOut[];
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: ChannelAlertOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: listChannelAlertsKey(),
        queryFn: ()=>listChannelAlerts(),
        ...options?.query
    });
}
export const listChannelFunnel = async (options?: RequestInit): Promise<{
    data: ChannelFunnelOut[];
}> =>{
    const res = await fetch("/api/fpa/channel_funnel", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const listChannelFunnelKey = ()=>{
    return [
        "/api/fpa/channel_funnel"
    ] as const;
};
export function useListChannelFunnel<TData = {
    data: ChannelFunnelOut[];
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: ChannelFunnelOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: listChannelFunnelKey(),
        queryFn: ()=>listChannelFunnel(),
        ...options?.query
    });
}
export function useListChannelFunnelSuspense<TData = {
    data: ChannelFunnelOut[];
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: ChannelFunnelOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: listChannelFunnelKey(),
        queryFn: ()=>listChannelFunnel(),
        ...options?.query
    });
}
export const recomputeForecast = async (data: ForecastRecomputeBody, options?: RequestInit): Promise<{
    data: ForecastKpiOut[];
}> =>{
    const res = await fetch("/api/fpa/forecast/recompute", {
        ...options,
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            ...options?.headers
        },
        body: JSON.stringify(data)
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export function useRecomputeForecast(options?: {
    mutation?: UseMutationOptions<{
        data: ForecastKpiOut[];
    }, ApiError, ForecastRecomputeBody>;
}) {
    return useMutation({
        mutationFn: (data)=>recomputeForecast(data),
        ...options?.mutation
    });
}
export const listForecastOutputs = async (options?: RequestInit): Promise<{
    data: ForecastKpiOut[];
}> =>{
    const res = await fetch("/api/fpa/forecast_outputs", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const listForecastOutputsKey = ()=>{
    return [
        "/api/fpa/forecast_outputs"
    ] as const;
};
export function useListForecastOutputs<TData = {
    data: ForecastKpiOut[];
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: ForecastKpiOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: listForecastOutputsKey(),
        queryFn: ()=>listForecastOutputs(),
        ...options?.query
    });
}
export function useListForecastOutputsSuspense<TData = {
    data: ForecastKpiOut[];
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: ForecastKpiOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: listForecastOutputsKey(),
        queryFn: ()=>listForecastOutputs(),
        ...options?.query
    });
}
export interface ListInteractionLogParams {
    limit?: number;
}
export const listInteractionLog = async (params?: ListInteractionLogParams, options?: RequestInit): Promise<{
    data: InteractionLogOut[];
}> =>{
    const searchParams = new URLSearchParams();
    if (params?.limit != null) searchParams.set("limit", String(params?.limit));
    const queryString = searchParams.toString();
    const url = queryString ? `/api/fpa/interaction_log?${queryString}` : "/api/fpa/interaction_log";
    const res = await fetch(url, {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const listInteractionLogKey = (params?: ListInteractionLogParams)=>{
    return [
        "/api/fpa/interaction_log",
        params
    ] as const;
};
export function useListInteractionLog<TData = {
    data: InteractionLogOut[];
}>(options?: {
    params?: ListInteractionLogParams;
    query?: Omit<UseQueryOptions<{
        data: InteractionLogOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: listInteractionLogKey(options?.params),
        queryFn: ()=>listInteractionLog(options?.params),
        ...options?.query
    });
}
export function useListInteractionLogSuspense<TData = {
    data: InteractionLogOut[];
}>(options?: {
    params?: ListInteractionLogParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: InteractionLogOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: listInteractionLogKey(options?.params),
        queryFn: ()=>listInteractionLog(options?.params),
        ...options?.query
    });
}
export interface ListKeyAssumptionBridgeParams {
    lob?: string | null;
}
export const listKeyAssumptionBridge = async (params?: ListKeyAssumptionBridgeParams, options?: RequestInit): Promise<{
    data: KeyAssumptionBridgeOut[];
}> =>{
    const searchParams = new URLSearchParams();
    if (params?.lob != null) searchParams.set("lob", String(params?.lob));
    const queryString = searchParams.toString();
    const url = queryString ? `/api/fpa/key_assumption_bridge?${queryString}` : "/api/fpa/key_assumption_bridge";
    const res = await fetch(url, {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const listKeyAssumptionBridgeKey = (params?: ListKeyAssumptionBridgeParams)=>{
    return [
        "/api/fpa/key_assumption_bridge",
        params
    ] as const;
};
export function useListKeyAssumptionBridge<TData = {
    data: KeyAssumptionBridgeOut[];
}>(options?: {
    params?: ListKeyAssumptionBridgeParams;
    query?: Omit<UseQueryOptions<{
        data: KeyAssumptionBridgeOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: listKeyAssumptionBridgeKey(options?.params),
        queryFn: ()=>listKeyAssumptionBridge(options?.params),
        ...options?.query
    });
}
export function useListKeyAssumptionBridgeSuspense<TData = {
    data: KeyAssumptionBridgeOut[];
}>(options?: {
    params?: ListKeyAssumptionBridgeParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: KeyAssumptionBridgeOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: listKeyAssumptionBridgeKey(options?.params),
        queryFn: ()=>listKeyAssumptionBridge(options?.params),
        ...options?.query
    });
}
export interface ListPerformanceParams {
    lob?: string | null;
}
export const listPerformance = async (params?: ListPerformanceParams, options?: RequestInit): Promise<{
    data: PerformanceMetricOut[];
}> =>{
    const searchParams = new URLSearchParams();
    if (params?.lob != null) searchParams.set("lob", String(params?.lob));
    const queryString = searchParams.toString();
    const url = queryString ? `/api/fpa/performance?${queryString}` : "/api/fpa/performance";
    const res = await fetch(url, {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const listPerformanceKey = (params?: ListPerformanceParams)=>{
    return [
        "/api/fpa/performance",
        params
    ] as const;
};
export function useListPerformance<TData = {
    data: PerformanceMetricOut[];
}>(options?: {
    params?: ListPerformanceParams;
    query?: Omit<UseQueryOptions<{
        data: PerformanceMetricOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: listPerformanceKey(options?.params),
        queryFn: ()=>listPerformance(options?.params),
        ...options?.query
    });
}
export function useListPerformanceSuspense<TData = {
    data: PerformanceMetricOut[];
}>(options?: {
    params?: ListPerformanceParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: PerformanceMetricOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: listPerformanceKey(options?.params),
        queryFn: ()=>listPerformance(options?.params),
        ...options?.query
    });
}
export interface ListPnlLinesParams {
    lob?: string | null;
}
export const listPnlLines = async (params?: ListPnlLinesParams, options?: RequestInit): Promise<{
    data: PnlLineOut[];
}> =>{
    const searchParams = new URLSearchParams();
    if (params?.lob != null) searchParams.set("lob", String(params?.lob));
    const queryString = searchParams.toString();
    const url = queryString ? `/api/fpa/pnl_lines?${queryString}` : "/api/fpa/pnl_lines";
    const res = await fetch(url, {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const listPnlLinesKey = (params?: ListPnlLinesParams)=>{
    return [
        "/api/fpa/pnl_lines",
        params
    ] as const;
};
export function useListPnlLines<TData = {
    data: PnlLineOut[];
}>(options?: {
    params?: ListPnlLinesParams;
    query?: Omit<UseQueryOptions<{
        data: PnlLineOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: listPnlLinesKey(options?.params),
        queryFn: ()=>listPnlLines(options?.params),
        ...options?.query
    });
}
export function useListPnlLinesSuspense<TData = {
    data: PnlLineOut[];
}>(options?: {
    params?: ListPnlLinesParams;
    query?: Omit<UseSuspenseQueryOptions<{
        data: PnlLineOut[];
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: listPnlLinesKey(options?.params),
        queryFn: ()=>listPnlLines(options?.params),
        ...options?.query
    });
}
export const fpaSummary = async (options?: RequestInit): Promise<{
    data: DashboardSummaryOut;
}> =>{
    const res = await fetch("/api/fpa/summary", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const fpaSummaryKey = ()=>{
    return [
        "/api/fpa/summary"
    ] as const;
};
export function useFpaSummary<TData = {
    data: DashboardSummaryOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: DashboardSummaryOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: fpaSummaryKey(),
        queryFn: ()=>fpaSummary(),
        ...options?.query
    });
}
export function useFpaSummarySuspense<TData = {
    data: DashboardSummaryOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: DashboardSummaryOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: fpaSummaryKey(),
        queryFn: ()=>fpaSummary(),
        ...options?.query
    });
}
export const version = async (options?: RequestInit): Promise<{
    data: VersionOut;
}> =>{
    const res = await fetch("/api/version", {
        ...options,
        method: "GET"
    });
    if (!res.ok) {
        const body = await res.text();
        let parsed: unknown;
        try {
            parsed = JSON.parse(body);
        } catch  {
            parsed = body;
        }
        throw new ApiError(res.status, res.statusText, parsed);
    }
    return {
        data: await res.json()
    };
};
export const versionKey = ()=>{
    return [
        "/api/version"
    ] as const;
};
export function useVersion<TData = {
    data: VersionOut;
}>(options?: {
    query?: Omit<UseQueryOptions<{
        data: VersionOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useQuery({
        queryKey: versionKey(),
        queryFn: ()=>version(),
        ...options?.query
    });
}
export function useVersionSuspense<TData = {
    data: VersionOut;
}>(options?: {
    query?: Omit<UseSuspenseQueryOptions<{
        data: VersionOut;
    }, ApiError, TData>, "queryKey" | "queryFn">;
}) {
    return useSuspenseQuery({
        queryKey: versionKey(),
        queryFn: ()=>version(),
        ...options?.query
    });
}
