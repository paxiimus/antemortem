// The Necropolis: released Final Words, public. Also the sealed envelope format they travel in.
import { api } from "./api.ts";

// A Final Word is sealed as a versioned JSON envelope (backend/core/final_word.py), not bare text,
// so fields like a resting place can go inside the seal later without touching the crypto.
// Readers ignore keys they don't know; bare text sealed before the envelope still reads.
export type FinalWord = { v: 1; text: string; [extra: string]: unknown };
export const encodeFinalWord = (text: string, extra: Record<string, unknown> = {}) => JSON.stringify({ ...extra, v: 1, text });
export function decodeFinalWord(s: string): FinalWord {
  try { const d = JSON.parse(s); if (d && d.v === 1 && typeof d.text === "string") return d; } catch {}
  return { v: 1, text: s };
}

export type Grave = { handle: string; name: string; released_at: string; excerpt: string };
export type FinalWordPage = Grave & { text: string; released_via: "contacts" | "timelock"; url: string };

export const REPORT_REASONS = [
  ["illegal", "Illegal content"], ["harassment", "Threats or harassment"], ["self_harm", "Suicide or self-harm"],
  ["alive", "This person isn't dead"], ["other", "Something else"],
] as const;
export type ReportReason = (typeof REPORT_REASONS)[number][0];

/** Filters are a plain query object, so browsing by place later is one more key, e.g. { country: "GB" }. */
export function fetchNecropolis(q: { before?: string | null } & Record<string, string | null | undefined> = {}) {
  const qs = Object.entries(q).filter(([, v]) => v).map(([k, v]) => `${k}=${encodeURIComponent(v!)}`).join("&");
  return api<{ results: Grave[]; next: string | null }>(`/necropolis/${qs && `?${qs}`}`);
}
export const fetchFinalWord = (handle: string) => api<FinalWordPage>(`/necropolis/${encodeURIComponent(handle)}`);
export const reportFinalWord = (handle: string, reason: ReportReason, detail: string) =>
  api(`/necropolis/${encodeURIComponent(handle)}/report`, { method: "POST", json: { reason, detail } });
