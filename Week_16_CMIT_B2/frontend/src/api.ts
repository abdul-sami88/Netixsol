const API_BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export type Vertical = "boutique" | "mobile_shop" | "bakery_grocery";

export interface AuthSession {
  access_token: string;
  user_id: string;
  org_id: string;
  org_name: string;
  role: string;
  vertical: Vertical;
}

export interface OnboardingStatus {
  org_id: string;
  status: string;
  current_step: number;
  vertical_selected: Vertical | null;
  started_at: string | null;
  completed_at: string | null;
  duration_seconds: number | null;
}

export interface DashboardSummary {
  org_id: string;
  org_name: string;
  vertical: string;
  products_count: number;
  customers_count: number;
  sales_count: number;
  total_revenue: number;
  bills_count: number;
  total_bills: number;
  low_stock_count: number;
}

export interface PnLSummary {
  org_id: string;
  total_revenue: number;
  estimated_cogs: number;
  gross_profit: number;
  confirmed_bills_expense: number;
  pending_bills_amount: number;
  net_profit: number;
  net_margin_pct: number;
}

export interface StagedProductRow {
  sku: string;
  name: string;
  category: string;
  price: number;
  cost: number;
  stock_qty: number;
  action: string;
  duplicate_of_id: string | null;
  validation_errors: string[];
}

export interface ExtractedBill {
  bill_id: string;
  status: string;
  provider: string;
  supplier: string;
  bill_date: string;
  items: { name: string; qty: number; unit_cost: number; line_total: number }[];
  computed_total: number;
  grand_total: number;
  math_valid: boolean;
  math_diff: number;
  warnings: string[];
}

export interface ForecastResponse {
  evaluation: {
    seasonal_naive_wape: number;
    ml_wape: number;
    winner: string;
  };
  low_stock_alerts: {
    product_id: string;
    sku: string;
    name: string;
    stock_qty: number;
    reorder_point: number;
    suggested_order_qty: number;
  }[];
  dead_stock_alerts: {
    product_id: string;
    sku: string;
    name: string;
    stock_qty: number;
    days_since_last_sale: number;
  }[];
  top_products: {
    product_id: string;
    name: string;
    total_sold_6m: number;
    revenue_6m: number;
  }[];
  slow_products: {
    product_id: string;
    name: string;
    total_sold_6m: number;
    stock_qty: number;
  }[];
  forecasts: {
    product_id: string;
    sku: string;
    name: string;
    stock_qty: number;
    avg_daily_demand: number;
    forecast_next_14d: number;
    reorder_point: number;
  }[];
}

export interface SegmentsResponse {
  total_customers: number;
  segment_counts: Record<string, number>;
  offers_by_segment: Record<string, string>;
  customers: {
    customer_id: string;
    name: string;
    recency_days: number;
    frequency: number;
    monetary: number;
    segment: string;
  }[];
}

export interface RecommendationsResponse {
  k: number;
  evaluation: {
    eval_baskets: number;
    precision_at_k_popularity_baseline: number;
    precision_at_k_personalized: number;
  };
  frequently_bought_together: {
    product_a: string;
    product_b: string;
    co_occurrence_count: number;
    bundle_discount_suggestion: string;
  }[];
}

async function request<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const isForm = options.body instanceof FormData;
  const headers: Record<string, string> = {
    ...(isForm ? {} : { "Content-Type": "application/json" }),
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Request failed");
  }
  return res.json() as Promise<T>;
}

export const api = {
  signup: (body: {
    email: string;
    full_name: string;
    password: string;
    organization_name: string;
    vertical: Vertical;
    currency: string;
  }) => request<AuthSession>("/api/v1/auth/signup", { method: "POST", body: JSON.stringify(body) }),

  login: (body: { email: string; password: string }) =>
    request<AuthSession>("/api/v1/auth/login", { method: "POST", body: JSON.stringify(body) }),

  onboardingStatus: (token: string) =>
    request<OnboardingStatus>("/api/v1/onboarding/status", {}, token),

  startOnboarding: (token: string, vertical: Vertical) =>
    request<OnboardingStatus>(
      "/api/v1/onboarding/start",
      { method: "POST", body: JSON.stringify({ vertical }) },
      token
    ),

  updateProfile: (
    token: string,
    body: { organization_name: string; vertical: Vertical; currency: string }
  ) =>
    request<OnboardingStatus>(
      "/api/v1/onboarding/profile",
      { method: "POST", body: JSON.stringify(body) },
      token
    ),

  addMember: (
    token: string,
    body: { email: string; full_name: string; password: string; role: "manager" | "staff" }
  ) => request("/api/v1/org/members", { method: "POST", body: JSON.stringify(body) }, token),

  seedStore: (token: string) =>
    request<{
      products_created: number;
      customers_created: number;
      sales_created: number;
      bills_created: number;
    }>("/api/v1/onboarding/seed", { method: "POST" }, token),

  completeOnboarding: (token: string) =>
    request<OnboardingStatus>("/api/v1/onboarding/complete", { method: "POST" }, token),

  dashboardSummary: (token: string) =>
    request<DashboardSummary>("/api/v1/dashboard/summary", {}, token),

  pnlSummary: (token: string) => request<PnLSummary>("/api/v1/analytics/pnl", {}, token),

  forecasts: (token: string) => request<ForecastResponse>("/api/v1/forecasts", {}, token),

  segments: (token: string) => request<SegmentsResponse>("/api/v1/customers/segments", {}, token),

  recommendations: (token: string) =>
    request<RecommendationsResponse>("/api/v1/recommendations", {}, token),

  uploadSpreadsheet: (token: string, file: File, useLlm: boolean) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("use_llm", String(useLlm));
    return request<{ column_mapping: Record<string, string>; rows: StagedProductRow[] }>(
      "/api/v1/catalog/import/spreadsheet",
      { method: "POST", body: fd },
      token
    );
  },

  uploadPriceListImage: (token: string, file: File, useLlm: boolean) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("use_llm", String(useLlm));
    return request<{ provider: string; rows: StagedProductRow[] }>(
      "/api/v1/catalog/import/image",
      { method: "POST", body: fd },
      token
    );
  },

  commitCatalog: (token: string, rows: StagedProductRow[]) =>
    request<{ created: number; updated: number; skipped: number }>(
      "/api/v1/catalog/import/commit",
      { method: "POST", body: JSON.stringify({ rows }) },
      token
    ),

  extractBill: (token: string, file: File, useLlm: boolean) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("use_llm", String(useLlm));
    return request<ExtractedBill>("/api/v1/bills/extract", { method: "POST", body: fd }, token);
  },

  confirmBill: (token: string, billId: string) =>
    request<{ stock_updated_products: number; products_created: number }>(
      `/api/v1/bills/${billId}/confirm`,
      { method: "POST" },
      token
    ),
};
