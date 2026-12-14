"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Check,
  CheckCircle2,
  Copy,
  CreditCard,
  Key,
  LogOut,
  Shield,
  Sparkles,
  Trash2,
} from "lucide-react";
import { useLocale } from "@/components/LocaleProvider";
import {
  ApiKeyInfo,
  AuthConfig,
  BillingConfig,
  createApiKey,
  createRazorpayOrder,
  createStripeCheckout,
  fetchAuthConfig,
  fetchBillingStatus,
  fetchMe,
  getStoredToken,
  getUserInitials,
  listApiKeys,
  loginAccount,
  loginWithGoogle,
  registerAccount,
  revokeApiKey,
  setStoredToken,
  switchPlan,
  UsageStatus,
  UserProfile,
  verifyRazorpayPayment,
} from "@/lib/api";

declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => { open: () => void };
    google?: {
      accounts?: {
        id?: {
          initialize: (opts: {
            client_id: string;
            callback: (resp: { credential?: string }) => void;
          }) => void;
          renderButton: (el: HTMLElement, opts: Record<string, unknown>) => void;
        };
      };
    };
  }
}

function loadRazorpayScript(): Promise<boolean> {
  if (typeof window === "undefined") return Promise.resolve(false);
  if (window.Razorpay) return Promise.resolve(true);
  return new Promise((resolve) => {
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

function loadGoogleScript(): Promise<boolean> {
  if (typeof window === "undefined") return Promise.resolve(false);
  if (window.google?.accounts?.id) return Promise.resolve(true);
  return new Promise((resolve) => {
    const existing = document.querySelector<HTMLScriptElement>(
      'script[src="https://accounts.google.com/gsi/client"]'
    );
    if (existing) {
      existing.addEventListener("load", () => resolve(true));
      existing.addEventListener("error", () => resolve(false));
      return;
    }
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

export default function AccountPage() {
  const { tr } = useLocale();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [usage, setUsage] = useState<UsageStatus | null>(null);
  const [billing, setBilling] = useState<BillingConfig | null>(null);
  const [authConfig, setAuthConfig] = useState<AuthConfig | null>(null);
  const [keys, setKeys] = useState<ApiKeyInfo[]>([]);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [keyName, setKeyName] = useState("");
  const [newKeySecret, setNewKeySecret] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);
  const [revokingId, setRevokingId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const googleBtnRef = useRef<HTMLDivElement | null>(null);

  const loadAccount = useCallback(async () => {
    try {
      const [status, cfg] = await Promise.all([fetchBillingStatus(), fetchAuthConfig()]);
      setBilling(status.billing);
      setUsage(status.usage);
      setAuthConfig(cfg);
      if (!cfg.allow_password_register) {
        setMode("login");
      }
    } catch {
      // ignore initial config error
    }

    if (!getStoredToken()) {
      setUser(null);
      setKeys([]);
      setLoading(false);
      return;
    }
    try {
      const me = await fetchMe();
      setUser(me);
      const [list, status] = await Promise.all([listApiKeys(), fetchBillingStatus()]);
      setKeys(list);
      setBilling(status.billing);
      setUsage(status.usage);
    } catch {
      setStoredToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      if (params.get("payment") === "success") {
        setNotice(tr("account.paymentSuccess"));
      } else if (params.get("payment") === "canceled") {
        setError(tr("account.paymentCanceled"));
      }
    }
    void loadAccount();
    const onAuthChange = () => {
      if (!getStoredToken()) {
        setUser(null);
        setKeys([]);
      }
    };
    window.addEventListener("pdfkit-auth-change", onAuthChange);
    return () => window.removeEventListener("pdfkit-auth-change", onAuthChange);
  }, [loadAccount, tr]);

  useEffect(() => {
    const slot = googleBtnRef.current;
    if (loading || user || !authConfig?.google_enabled || !authConfig.google_client_id || !slot) {
      if (slot) slot.innerHTML = "";
      return;
    }
    let active = true;
    void loadGoogleScript().then((loaded) => {
      if (!active || !loaded || !window.google?.accounts?.id || !googleBtnRef.current) return;
      googleBtnRef.current.innerHTML = "";
      window.google.accounts.id.initialize({
        client_id: authConfig.google_client_id!,
        callback: async (response: { credential?: string }) => {
          if (!response.credential) return;
          setError(null);
          setNotice(null);
          try {
            const res = await loginWithGoogle(response.credential);
            setStoredToken(res.access_token);
            setUser(res.user);
            const [list, status] = await Promise.all([listApiKeys(), fetchBillingStatus()]);
            setKeys(list);
            setBilling(status.billing);
            setUsage(status.usage);
          } catch (err) {
            setError(err instanceof Error ? err.message : tr("tool.errorUnknown"));
          }
        },
      });
      window.google.accounts.id.renderButton(googleBtnRef.current, {
        theme: "outline",
        size: "large",
        width: 360,
        text: "continue_with",
        shape: "rectangular",
      });
    });
    return () => {
      active = false;
      if (slot) slot.innerHTML = "";
    };
  }, [authConfig, loading, tr, user]);

  const handleAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res =
        mode === "register"
          ? await registerAccount(email, password)
          : await loginAccount(email, password);
      setStoredToken(res.access_token);
      setUser(res.user);
      setPassword("");
      const [list, status] = await Promise.all([listApiKeys(), fetchBillingStatus()]);
      setKeys(list);
      setBilling(status.billing);
      setUsage(status.usage);
    } catch (err) {
      setError(err instanceof Error ? err.message : tr("tool.errorUnknown"));
    }
  };

  const handleCreateKey = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNewKeySecret(null);
    setCopiedKey(false);
    try {
      const created = await createApiKey(keyName || "API Key");
      setKeyName("");
      if (created.api_key) setNewKeySecret(created.api_key);
      setKeys(await listApiKeys());
    } catch (err) {
      setError(err instanceof Error ? err.message : tr("tool.errorUnknown"));
    }
  };

  const handleCopySecret = async () => {
    if (!newKeySecret) return;
    try {
      await navigator.clipboard.writeText(newKeySecret);
      setCopiedKey(true);
      setTimeout(() => setCopiedKey(false), 2000);
    } catch {
      // clipboard fallback ignored
    }
  };

  const handleRevoke = async (id: string) => {
    setError(null);
    setRevokingId(id);
    try {
      await revokeApiKey(id);
      setKeys(await listApiKeys());
    } catch (err) {
      setError(err instanceof Error ? err.message : tr("tool.errorUnknown"));
    } finally {
      setRevokingId(null);
    }
  };

  const handleDemoPlanChange = async (target: "free" | "pro") => {
    setError(null);
    try {
      const updated = await switchPlan(target);
      setUser(updated);
      const status = await fetchBillingStatus();
      setUsage(status.usage);
    } catch (err) {
      setError(err instanceof Error ? err.message : tr("tool.errorUnknown"));
    }
  };

  const handleRazorpayPay = async () => {
    if (!user) return;
    setError(null);
    setNotice(null);
    try {
      const loaded = await loadRazorpayScript();
      if (!loaded || !window.Razorpay) {
        throw new Error(tr("tool.errorUnknown"));
      }
      const order = await createRazorpayOrder();
      const rzp = new window.Razorpay({
        key: order.key_id,
        amount: order.amount,
        currency: order.currency,
        name: tr("app.name"),
        description: tr("account.upgradeTitle"),
        order_id: order.order_id,
        prefill: { email: user.email },
        handler: async (resp: {
          razorpay_order_id: string;
          razorpay_payment_id: string;
          razorpay_signature: string;
        }) => {
          try {
            const updated = await verifyRazorpayPayment(resp);
            setUser(updated);
            setNotice(tr("account.paymentSuccess"));
            const status = await fetchBillingStatus();
            setUsage(status.usage);
          } catch (err) {
            setError(err instanceof Error ? err.message : tr("tool.errorUnknown"));
          }
        },
      });
      rzp.open();
    } catch (err) {
      setError(err instanceof Error ? err.message : tr("tool.errorUnknown"));
    }
  };

  const handleStripePay = async () => {
    setError(null);
    try {
      const origin = window.location.origin;
      const session = await createStripeCheckout(
        `${origin}/account?payment=success`,
        `${origin}/account?payment=canceled`
      );
      window.location.href = session.checkout_url;
    } catch (err) {
      setError(err instanceof Error ? err.message : tr("tool.errorUnknown"));
    }
  };

  const handleLogout = () => {
    setStoredToken(null);
    setUser(null);
    setKeys([]);
    setNewKeySecret(null);
    setNotice(null);
    setError(null);
  };

  const stdPercent = usage
    ? Math.min(100, (usage.standard_used / Math.max(1, usage.standard_limit)) * 100)
    : 0;
  const aiPercent = usage
    ? Math.min(100, (usage.ai_used / Math.max(1, usage.ai_limit)) * 100)
    : 0;

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
      <div className="mb-6">
        <h1 className="text-2xl font-extrabold tracking-tight text-slate-900 sm:text-3xl">
          {tr("account.title")}
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">{tr("account.subtitle")}</p>
      </div>

      {notice && (
        <div className="mb-5 flex items-center gap-2.5 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800 shadow-sm">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
          <span>{notice}</span>
        </div>
      )}

      {error && (
        <div className="mb-5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 shadow-sm">
          {error}
        </div>
      )}

      {loading ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500 shadow-sm">
          {tr("home.loadingTools")}
        </div>
      ) : !user ? (
        <div key="auth-logged-out" className="mx-auto max-w-md space-y-5">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-7">
            <div className="mb-5">
              <h2 className="text-lg font-bold text-slate-900">{tr("account.signIn")}</h2>
              <p className="mt-1 text-xs text-slate-500">{tr("account.registerDisabled")}</p>
            </div>

            <div className="space-y-2">
              {authConfig?.google_enabled && authConfig.google_client_id ? (
                <div
                  key="google-gsi-slot"
                  ref={googleBtnRef}
                  className="flex min-h-[44px] justify-center"
                />
              ) : (
                <div>
                  <button
                    type="button"
                    disabled
                    className="inline-flex w-full items-center justify-center gap-2.5 rounded-xl border border-slate-300 bg-slate-50 px-4 py-2.5 text-sm font-semibold text-slate-500 opacity-75"
                  >
                    <svg className="h-4 w-4" viewBox="0 0 24 24" aria-hidden="true">
                      <path
                        fill="#4285F4"
                        d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
                      />
                      <path
                        fill="#34A853"
                        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
                      />
                      <path
                        fill="#FBBC05"
                        d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
                      />
                      <path
                        fill="#EA4335"
                        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
                      />
                    </svg>
                    {tr("account.continueGoogle")}
                  </button>
                  <p className="mt-1.5 text-xs text-amber-700">{tr("account.googleUnconfigured")}</p>
                </div>
              )}
            </div>

            <div className="relative my-5 flex items-center">
              <div className="flex-grow border-t border-slate-200" />
              <span className="mx-3 text-[11px] font-medium uppercase tracking-wider text-slate-400">
                {tr("account.orEmail")}
              </span>
              <div className="flex-grow border-t border-slate-200" />
            </div>

            <form onSubmit={handleAuth} className="space-y-4">
              {authConfig?.allow_password_register && (
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setMode("login")}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                      mode === "login"
                        ? "bg-brand-500 text-white"
                        : "bg-slate-100 text-slate-700"
                    }`}
                  >
                    {tr("account.signIn")}
                  </button>
                  <button
                    type="button"
                    onClick={() => setMode("register")}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                      mode === "register"
                        ? "bg-brand-500 text-white"
                        : "bg-slate-100 text-slate-700"
                    }`}
                  >
                    {tr("account.register")}
                  </button>
                </div>
              )}

              <div>
                <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                  {tr("account.email")}
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
                />
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                  {tr("account.password")}
                </label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
                />
              </div>

              <button
                type="submit"
                className="w-full rounded-xl bg-brand-500 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-600"
              >
                {mode === "register" && authConfig?.allow_password_register
                  ? tr("account.register")
                  : tr("account.signIn")}
              </button>
            </form>
          </div>
        </div>
      ) : (
        <div key="auth-signed-in" className="space-y-6">
          {/* Profile Summary Card */}
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex items-center gap-4">
              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-brand-50 text-base font-bold text-brand-600 ring-1 ring-brand-500/20">
                {getUserInitials(user.name, user.email)}
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-base font-bold text-slate-900">
                    {user.name || user.email}
                  </h2>
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wide ${
                      user.plan === "pro"
                        ? "bg-brand-500 text-white"
                        : "bg-slate-100 text-slate-700"
                    }`}
                  >
                    <Shield className="h-3 w-3" />
                    {user.plan}
                  </span>
                </div>
                <p className="mt-0.5 text-xs text-slate-500">
                  {user.email}
                  {user.auth_provider === "google" ? ` · ${tr("account.signedInGoogle")}` : ""}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              {user.plan === "pro" && (
                <button
                  type="button"
                  onClick={() => void handleDemoPlanChange("free")}
                  className="rounded-xl border border-slate-300 px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
                >
                  {tr("account.switchToFree")}
                </button>
              )}
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
              >
                <LogOut className="h-3.5 w-3.5" />
                {tr("account.signOut")}
              </button>
            </div>
          </div>

          <div className="grid gap-6 md:grid-cols-2">
            {/* Daily Usage Quota */}
            {usage && (
              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="mb-4 flex items-center justify-between">
                  <h3 className="text-sm font-bold text-slate-900">{tr("account.usageTitle")}</h3>
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                    {usage.day}
                  </span>
                </div>

                <div className="space-y-4">
                  <div>
                    <div className="mb-1.5 flex justify-between text-xs font-medium text-slate-600">
                      <span>{tr("account.standardRuns")}</span>
                      <span className="font-semibold text-slate-900">
                        {usage.standard_used} / {usage.standard_limit}
                      </span>
                    </div>
                    <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-brand-500 transition-all"
                        style={{ width: `${stdPercent}%` }}
                      />
                    </div>
                  </div>

                  <div>
                    <div className="mb-1.5 flex justify-between text-xs font-medium text-slate-600">
                      <span>{tr("account.aiRuns")}</span>
                      <span className="font-semibold text-slate-900">
                        {usage.ai_used} / {usage.ai_limit}
                      </span>
                    </div>
                    <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-emerald-500 transition-all"
                        style={{ width: `${aiPercent}%` }}
                      />
                    </div>
                  </div>
                </div>

                <p className="mt-4 border-t border-slate-100 pt-3 text-xs text-slate-500">
                  {tr("account.currentPlan")}:{" "}
                  <span className="font-semibold text-slate-700">{user.limits.daily_runs_label}</span>
                </p>
              </div>
            )}

            {/* Upgrade / Plan Card */}
            {user.plan === "free" && billing && (
              <div className="flex flex-col justify-between rounded-2xl border border-brand-500/25 bg-gradient-to-br from-rose-50/70 via-white to-white p-6 shadow-sm">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-brand-500 text-white">
                      <Sparkles className="h-4 w-4" />
                    </span>
                    <h3 className="text-sm font-bold text-slate-900">
                      {tr("account.upgradeTitle")}
                    </h3>
                  </div>
                  <p className="mt-2.5 text-xs leading-relaxed text-slate-600">
                    {tr("account.upgradeSubtitle")}
                  </p>
                </div>

                <div className="mt-5 flex flex-wrap gap-2.5">
                  {billing.razorpay_enabled && (
                    <button
                      type="button"
                      onClick={() => void handleRazorpayPay()}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-brand-600"
                    >
                      <CreditCard className="h-3.5 w-3.5" />
                      {tr("account.payRazorpay", {
                        amount: Math.round(billing.pro_price_inr_paise / 100),
                      })}
                    </button>
                  )}
                  {billing.stripe_enabled && (
                    <button
                      type="button"
                      onClick={() => void handleStripePay()}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-slate-800"
                    >
                      <CreditCard className="h-3.5 w-3.5" />
                      {tr("account.payStripe", {
                        amount: (billing.pro_price_usd_cents / 100).toFixed(0),
                      })}
                    </button>
                  )}
                  {billing.demo_upgrade_enabled && (
                    <button
                      type="button"
                      onClick={() => void handleDemoPlanChange("pro")}
                      className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      {tr("account.switchToPro")}
                    </button>
                  )}
                  {!billing.razorpay_enabled &&
                    !billing.stripe_enabled &&
                    !billing.demo_upgrade_enabled && (
                      <div className="w-full rounded-xl border border-slate-200 bg-white/80 px-3.5 py-2.5 text-xs text-slate-600">
                        {tr("account.gatewaysUnconfigured")}
                      </div>
                    )}
                </div>
              </div>
            )}
          </div>

          {/* Developer API Keys */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h3 className="mb-4 flex items-center gap-2 text-sm font-bold text-slate-900">
              <Key className="h-4 w-4 text-brand-500" />
              {tr("account.apiKeysTitle")}
            </h3>

            <form onSubmit={handleCreateKey} className="mb-5 flex flex-col gap-2.5 sm:flex-row">
              <input
                type="text"
                value={keyName}
                onChange={(e) => setKeyName(e.target.value)}
                placeholder={tr("account.keyNamePlaceholder")}
                className="flex-1 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
              />
              <button
                type="submit"
                className="rounded-xl bg-brand-500 px-5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-brand-600"
              >
                {tr("account.createKey")}
              </button>
            </form>

            {newKeySecret && (
              <div className="mb-5 rounded-xl border border-emerald-200 bg-emerald-50 p-3.5 text-xs text-emerald-900">
                <div className="flex items-center justify-between gap-2">
                  <p className="font-semibold">{tr("account.copyWarning")}</p>
                  <button
                    type="button"
                    onClick={() => void handleCopySecret()}
                    className="inline-flex items-center gap-1 rounded-lg bg-white px-2.5 py-1 font-semibold text-emerald-800 ring-1 ring-emerald-200 hover:bg-emerald-100"
                  >
                    {copiedKey ? (
                      <>
                        <Check className="h-3.5 w-3.5" />
                        {tr("account.copied")}
                      </>
                    ) : (
                      <>
                        <Copy className="h-3.5 w-3.5" />
                        {tr("account.copyKey")}
                      </>
                    )}
                  </button>
                </div>
                <code className="mt-2 block break-all rounded-lg bg-white/80 px-2.5 py-1.5 font-mono text-emerald-950">
                  {newKeySecret}
                </code>
              </div>
            )}

            {keys.length === 0 ? (
              <p className="rounded-xl border border-dashed border-slate-200 bg-slate-50/60 px-4 py-6 text-center text-xs text-slate-500">
                {tr("account.noKeys")}
              </p>
            ) : (
              <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200">
                {keys.map((item) => (
                  <li
                    key={item.id}
                    className="flex items-center justify-between gap-3 px-4 py-3 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <p className="truncate font-semibold text-slate-800">{item.name}</p>
                        {item.revoked ? (
                          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-500">
                            {tr("account.revoked")}
                          </span>
                        ) : (
                          <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold uppercase text-emerald-700">
                            {tr("account.activeStatus")}
                          </span>
                        )}
                      </div>
                      <code className="mt-0.5 block font-mono text-slate-500">
                        {item.key_prefix}...
                      </code>
                    </div>

                    {!item.revoked && (
                      <button
                        type="button"
                        disabled={revokingId === item.id}
                        onClick={() => void handleRevoke(item.id)}
                        className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-red-200 bg-red-50/60 px-2.5 py-1.5 font-semibold text-red-600 transition hover:bg-red-100 disabled:opacity-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        {tr("account.revoke")}
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
