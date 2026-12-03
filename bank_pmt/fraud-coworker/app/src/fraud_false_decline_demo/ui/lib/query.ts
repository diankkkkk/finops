import { ApiError } from "@/lib/api";

/** The gateway and the warehouse answer 502, 503 and 504 while they wake: those, and a dropped network hop, are retried up
 * to three times. Every other answer is the answer: a 4xx (not found, refused, approval required) and a 500 (a refusal the
 * server could not map) are shown at once, so the page never holds a skeleton up on a failure that will not change. */
const TRANSIENT_STATUS = new Set([502, 503, 504]);
export function retryQuery(failureCount: number, error: unknown): boolean {
  if (failureCount >= 3) return false;
  if (error instanceof ApiError) return TRANSIENT_STATUS.has(error.status);
  return error instanceof TypeError;  // fetch rejects with a TypeError when the network does not answer
}

export function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}
