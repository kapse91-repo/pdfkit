export interface OptionChoice {
  value: string;
  label: string;
}

export interface ToolOption {
  name: string;
  label: string;
  type: "select" | "number" | "text" | "password" | "boolean";
  default: string | number | boolean | null;
  choices: OptionChoice[];
  min: number | null;
  max: number | null;
  step: number | null;
  placeholder: string | null;
  required: boolean;
  description: string;
}

export interface ToolMetadata {
  slug: string;
  title: string;
  category: string;
  accepts: string[];
  multiple: boolean;
  options: ToolOption[];
  description: string;
}

export interface JobStatusResponse {
  job_id: string;
  slug: string;
  status: "queued" | "processing" | "completed" | "failed";
  progress: number;
  message: string;
  output_filename: string | null;
  error: string | null;
}

export interface UserProfile {
  id: string;
  email: string;
  name?: string | null;
  auth_provider?: string;
  plan: "free" | "pro";
  limits: {
    name: string;
    max_batch_steps: number;
    max_api_keys: number;
    daily_standard_limit: number;
    daily_ai_limit: number;
    daily_runs_label: string;
  };
}

export interface AuthConfig {
  google_enabled: boolean;
  google_client_id: string | null;
  allow_password_register: boolean;
}

export interface PdfPagePreviewItem {
  page: number;
  width: number;
  height: number;
  thumbnail: string;
}

export interface PdfPreviewResponse {
  total_pages: number;
  rendered_pages: number;
  pages: PdfPagePreviewItem[];
}

export interface UsageStatus {
  day: string;
  plan: "free" | "pro";
  standard_used: number;
  standard_limit: number;
  ai_used: number;
  ai_limit: number;
}

export interface BillingConfig {
  razorpay_enabled: boolean;
  razorpay_key_id: string | null;
  stripe_enabled: boolean;
  demo_upgrade_enabled: boolean;
  pro_price_inr_paise: number;
  pro_price_usd_cents: number;
}

export interface ApiKeyInfo {
  id: string;
  name: string;
  key_prefix: string;
  created_at: number;
  revoked: boolean;
  api_key?: string;
}

interface ApiErrorPayload {
  error?: {
    code?: string;
    message?: string;
  };
  detail?: string;
}

export function getApiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

export function getUserInitials(name: string | null | undefined, email: string): string {
  const src = (name || email).trim();
  if (!src) return "U";
  const parts = src.split(/[\s@._-]+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return src.slice(0, 2).toUpperCase();
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("pdfkit-token");
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem("pdfkit-token", token);
  } else {
    window.localStorage.removeItem("pdfkit-token");
  }
  window.dispatchEvent(new Event("pdfkit-auth-change"));
}

function authHeaders(): Record<string, string> {
  const token = getStoredToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export class ApiRequestError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.code = code;
  }
}

export function isUpgradeRequiredError(err: unknown): boolean {
  if (err instanceof ApiRequestError) {
    return (
      err.status === 402 ||
      err.code === "quota_exceeded" ||
      err.code === "ai_quota_exceeded" ||
      err.code === "batch_step_limit"
    );
  }
  return false;
}

async function toApiError(response: Response): Promise<ApiRequestError> {
  try {
    const data = (await response.json()) as ApiErrorPayload;
    if (data?.error?.message) {
      return new ApiRequestError(data.error.message, response.status, data.error.code);
    }
    if (data?.detail) {
      return new ApiRequestError(data.detail, response.status);
    }
  } catch {
    // ignore parse error
  }
  return new ApiRequestError(
    response.statusText || `HTTP ${response.status}`,
    response.status
  );
}

async function parseErrorMessage(response: Response): Promise<string> {
  return (await toApiError(response)).message;
}

export async function fetchTools(): Promise<ToolMetadata[]> {
  const response = await fetch(`${getApiBaseUrl()}/api/tools`, { cache: "no-store" });
  if (!response.ok) throw new Error(await parseErrorMessage(response));
  const data = (await response.json()) as { tools: ToolMetadata[] };
  return data.tools || [];
}

export async function fetchPdfPreview(
  file: File,
  maxPages = 24
): Promise<PdfPreviewResponse> {
  const formData = new FormData();
  formData.append("files", file);
  formData.append("max_pages", String(maxPages));

  const response = await fetch(`${getApiBaseUrl()}/api/preview/pages`, {
    method: "POST",
    body: formData,
  });
  if (!response.ok) throw await toApiError(response);
  return (await response.json()) as PdfPreviewResponse;
}

export async function runTool(
  slug: string,
  files: File[],
  options: Record<string, string | number | boolean | null>
): Promise<JobStatusResponse> {
  const formData = new FormData();
  for (const file of files) formData.append("files", file);
  formData.append("options", JSON.stringify(options));

  const response = await fetch(`${getApiBaseUrl()}/api/run/${encodeURIComponent(slug)}`, {
    method: "POST",
    headers: authHeaders(),
    body: formData,
  });
  if (!response.ok) throw await toApiError(response);
  return (await response.json()) as JobStatusResponse;
}

export async function importCloudAndRun(
  slug: string,
  url: string,
  options: Record<string, string | number | boolean | null>
): Promise<JobStatusResponse> {
  const response = await fetch(`${getApiBaseUrl()}/api/import/cloud`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ slug, url, options }),
  });
  if (!response.ok) throw await toApiError(response);
  return (await response.json()) as JobStatusResponse;
}

export async function runBatch(
  files: File[],
  steps: Array<{ slug: string; options: Record<string, string | number | boolean | null> }>
): Promise<JobStatusResponse> {
  const formData = new FormData();
  for (const file of files) formData.append("files", file);
  formData.append("steps", JSON.stringify(steps));

  const response = await fetch(`${getApiBaseUrl()}/api/batch`, {
    method: "POST",
    headers: authHeaders(),
    body: formData,
  });
  if (!response.ok) throw await toApiError(response);
  return (await response.json()) as JobStatusResponse;
}

export async function fetchJobStatus(jobId: string): Promise<JobStatusResponse> {
  const response = await fetch(`${getApiBaseUrl()}/api/jobs/${encodeURIComponent(jobId)}`, {
    cache: "no-store",
  });
  if (!response.ok) throw new Error(await parseErrorMessage(response));
  return (await response.json()) as JobStatusResponse;
}

export function getDownloadUrl(jobId: string): string {
  return `${getApiBaseUrl()}/api/download/${encodeURIComponent(jobId)}`;
}

export async function fetchAuthConfig(): Promise<AuthConfig> {
  const res = await fetch(`${getApiBaseUrl()}/api/auth/config`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return (await res.json()) as AuthConfig;
}

export async function loginWithGoogle(
  idToken: string
): Promise<{ user: UserProfile; access_token: string }> {
  const res = await fetch(`${getApiBaseUrl()}/api/auth/google`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id_token: idToken }),
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return (await res.json()) as { user: UserProfile; access_token: string };
}

export async function registerAccount(
  email: string,
  password: string
): Promise<{ user: UserProfile; access_token: string }> {
  const res = await fetch(`${getApiBaseUrl()}/api/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return (await res.json()) as { user: UserProfile; access_token: string };
}

export async function loginAccount(
  email: string,
  password: string
): Promise<{ user: UserProfile; access_token: string }> {
  const res = await fetch(`${getApiBaseUrl()}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return (await res.json()) as { user: UserProfile; access_token: string };
}

export async function fetchMe(): Promise<UserProfile> {
  const res = await fetch(`${getApiBaseUrl()}/api/auth/me`, {
    headers: authHeaders(),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  const data = (await res.json()) as { user: UserProfile };
  return data.user;
}

export async function fetchMeWithUsage(): Promise<{ user: UserProfile; usage: UsageStatus }> {
  const res = await fetch(`${getApiBaseUrl()}/api/auth/me`, {
    headers: authHeaders(),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return (await res.json()) as { user: UserProfile; usage: UsageStatus };
}

export async function switchPlan(plan: "free" | "pro"): Promise<UserProfile> {
  const res = await fetch(`${getApiBaseUrl()}/api/auth/plan`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ plan }),
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  const data = (await res.json()) as { user: UserProfile };
  return data.user;
}

export async function listApiKeys(): Promise<ApiKeyInfo[]> {
  const res = await fetch(`${getApiBaseUrl()}/api/keys`, {
    headers: authHeaders(),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  const data = (await res.json()) as { keys: ApiKeyInfo[] };
  return data.keys || [];
}

export async function createApiKey(name: string): Promise<ApiKeyInfo> {
  const res = await fetch(`${getApiBaseUrl()}/api/keys`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ name }),
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return (await res.json()) as ApiKeyInfo;
}

export async function revokeApiKey(keyId: string): Promise<void> {
  const res = await fetch(`${getApiBaseUrl()}/api/keys/${encodeURIComponent(keyId)}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
}

export async function fetchBillingStatus(): Promise<{ billing: BillingConfig; usage: UsageStatus }> {
  const res = await fetch(`${getApiBaseUrl()}/api/billing/status`, {
    headers: authHeaders(),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return (await res.json()) as { billing: BillingConfig; usage: UsageStatus };
}

export async function createRazorpayOrder(): Promise<{
  order_id: string;
  amount: number;
  currency: string;
  key_id: string;
}> {
  const res = await fetch(`${getApiBaseUrl()}/api/billing/razorpay/order`, {
    method: "POST",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return (await res.json()) as {
    order_id: string;
    amount: number;
    currency: string;
    key_id: string;
  };
}

export async function verifyRazorpayPayment(payload: {
  razorpay_order_id: string;
  razorpay_payment_id: string;
  razorpay_signature: string;
}): Promise<UserProfile> {
  const res = await fetch(`${getApiBaseUrl()}/api/billing/razorpay/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  const data = (await res.json()) as { user: UserProfile };
  return data.user;
}

export async function createStripeCheckout(
  successUrl: string,
  cancelUrl: string
): Promise<{ session_id: string; checkout_url: string }> {
  const res = await fetch(`${getApiBaseUrl()}/api/billing/stripe/checkout`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ success_url: successUrl, cancel_url: cancelUrl }),
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return (await res.json()) as { session_id: string; checkout_url: string };
}
