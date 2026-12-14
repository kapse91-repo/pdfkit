export interface RecentJobEntry {
  jobId: string;
  slug: string;
  toolTitle: string;
  outputFilename: string;
  completedAt: number;
  expiresAt: number;
}

const STORAGE_KEY = "pdfkit-recent-jobs";
const RETENTION_MS = 30 * 60 * 1000;
const MAX_ITEMS = 10;

function notifyChange(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event("pdfkit-recent-jobs-change"));
  }
}

export function getRecentJobs(): RecentJobEntry[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    const now = Date.now();
    const active = parsed.filter(
      (item): item is RecentJobEntry =>
        Boolean(item) &&
        typeof item === "object" &&
        typeof (item as RecentJobEntry).jobId === "string" &&
        typeof (item as RecentJobEntry).expiresAt === "number" &&
        (item as RecentJobEntry).expiresAt > now
    );
    if (active.length !== parsed.length) {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(active));
    }
    return active;
  } catch {
    return [];
  }
}

export function recordRecentJob(entry: {
  jobId: string;
  slug: string;
  toolTitle: string;
  outputFilename: string;
}): void {
  if (typeof window === "undefined") return;
  const now = Date.now();
  const current = getRecentJobs().filter((item) => item.jobId !== entry.jobId);
  const next: RecentJobEntry[] = [
    {
      ...entry,
      completedAt: now,
      expiresAt: now + RETENTION_MS,
    },
    ...current,
  ].slice(0, MAX_ITEMS);
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  notifyChange();
}

export function removeRecentJob(jobId: string): void {
  if (typeof window === "undefined") return;
  const next = getRecentJobs().filter((item) => item.jobId !== jobId);
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  notifyChange();
}

export function clearRecentJobs(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(STORAGE_KEY);
  notifyChange();
}

export function formatRemainingMs(ms: number): string {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const mins = Math.floor(totalSec / 60);
  const secs = totalSec % 60;
  return `${mins}m ${String(secs).padStart(2, "0")}s`;
}
