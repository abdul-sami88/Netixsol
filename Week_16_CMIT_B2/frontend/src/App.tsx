import { useEffect, useState } from "react";
import {
  api,
  AuthSession,
  DashboardSummary,
  ExtractedBill,
  ForecastResponse,
  OnboardingStatus,
  PnLSummary,
  RecommendationsResponse,
  SegmentsResponse,
  StagedProductRow,
  Vertical,
} from "./api";

const VERTICAL_LABELS: Record<Vertical, string> = {
  boutique: "Apparel Boutique",
  mobile_shop: "Mobile & Accessories Shop",
  bakery_grocery: "Bakery & Neighborhood Grocery",
};

type DashTab = "overview" | "import" | "forecasts" | "segments";

export function App() {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [mode, setMode] = useState<"signup" | "login">("signup");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [orgName, setOrgName] = useState("");
  const [vertical, setVertical] = useState<Vertical>("boutique");
  const [currency, setCurrency] = useState("USD");
  const [error, setError] = useState<string | null>(null);

  const [onboarding, setOnboarding] = useState<OnboardingStatus | null>(null);
  const [step, setStep] = useState(1);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [seedInfo, setSeedInfo] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Staff invite state
  const [staffEmail, setStaffEmail] = useState("");
  const [staffName, setStaffName] = useState("");
  const [staffRole, setStaffRole] = useState<"manager" | "staff">("staff");
  const [staffAdded, setStaffAdded] = useState<string[]>([]);

  // Day 2 Owner Dashboard state
  const [tab, setTab] = useState<DashTab>("overview");
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [pnl, setPnl] = useState<PnLSummary | null>(null);
  const [forecasts, setForecasts] = useState<ForecastResponse | null>(null);
  const [segments, setSegments] = useState<SegmentsResponse | null>(null);
  const [recs, setRecs] = useState<RecommendationsResponse | null>(null);

  // Import & Bill Extraction state
  const [useLlm, setUseLlm] = useState(false);
  const [stagedRows, setStagedRows] = useState<StagedProductRow[]>([]);
  const [importMsg, setImportMsg] = useState<string | null>(null);
  const [billDraft, setBillDraft] = useState<ExtractedBill | null>(null);

  async function loadDashboardData(token: string) {
    const [sum, pnlData, fc, seg, rec] = await Promise.all([
      api.dashboardSummary(token),
      api.pnlSummary(token),
      api.forecasts(token),
      api.segments(token),
      api.recommendations(token),
    ]);
    setSummary(sum);
    setPnl(pnlData);
    setForecasts(fc);
    setSegments(seg);
    setRecs(rec);
  }

  useEffect(() => {
    if (!session) return;
    api.onboardingStatus(session.access_token).then((st) => {
      setOnboarding(st);
      if (st.status === "completed") {
        setStep(4);
        loadDashboardData(session.access_token).catch(() => {});
      }
    });
  }, [session]);

  useEffect(() => {
    if (!onboarding?.started_at || onboarding.status === "completed") return;
    const startMs = new Date(onboarding.started_at).getTime();
    const id = setInterval(() => {
      setElapsedSec(Math.max(0, Math.round((Date.now() - startMs) / 1000)));
    }, 500);
    return () => clearInterval(id);
  }, [onboarding]);

  async function handleAuth(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const auth =
        mode === "signup"
          ? await api.signup({
              email,
              full_name: fullName,
              password,
              organization_name: orgName,
              vertical,
              currency,
            })
          : await api.login({ email, password });
      setSession(auth);
      setOrgName(auth.org_name);
      setVertical(auth.vertical);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleStep1() {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      await api.startOnboarding(session.access_token, vertical);
      const st = await api.updateProfile(session.access_token, {
        organization_name: orgName,
        vertical,
        currency,
      });
      setOnboarding(st);
      setStep(2);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setBusy(false);
    }
  }

  async function handleInviteStaff(e: React.FormEvent) {
    e.preventDefault();
    if (!session || !staffEmail || !staffName) return;
    setBusy(true);
    setError(null);
    try {
      await api.addMember(session.access_token, {
        email: staffEmail,
        full_name: staffName,
        password: "TempStaffPass123!",
        role: staffRole,
      });
      setStaffAdded((prev) => [...prev, `${staffName} (${staffRole})`]);
      setStaffEmail("");
      setStaffName("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to invite member");
    } finally {
      setBusy(false);
    }
  }

  async function handleSeedAndFinish() {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      const seeded = await api.seedStore(session.access_token);
      setSeedInfo(
        `Loaded ${seeded.products_created} products, ${seeded.customers_created} customers, ${seeded.sales_created} sales (6 months), and ${seeded.bills_created} bills.`
      );
      const completed = await api.completeOnboarding(session.access_token);
      setOnboarding(completed);
      await loadDashboardData(session.access_token);
      setStep(4);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Onboarding failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleCatalogFile(file: File, kind: "sheet" | "image") {
    if (!session) return;
    setBusy(true);
    setError(null);
    setImportMsg(null);
    try {
      if (kind === "sheet") {
        const res = await api.uploadSpreadsheet(session.access_token, file, useLlm);
        setStagedRows(res.rows);
        setImportMsg(`Mapped ${Object.keys(res.column_mapping).length} columns across ${res.rows.length} rows.`);
      } else {
        const res = await api.uploadPriceListImage(session.access_token, file, useLlm);
        setStagedRows(res.rows);
        setImportMsg(`Extracted ${res.rows.length} products using ${res.provider}.`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleCommitCatalog() {
    if (!session || stagedRows.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.commitCatalog(session.access_token, stagedRows);
      setImportMsg(`Committed: ${res.created} created, ${res.updated} updated, ${res.skipped} skipped.`);
      setStagedRows([]);
      await loadDashboardData(session.access_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Commit failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleBillUpload(file: File) {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.extractBill(session.access_token, file, useLlm);
      setBillDraft(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bill extraction failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirmBill() {
    if (!session || !billDraft) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.confirmBill(session.access_token, billDraft.bill_id);
      setImportMsg(
        `Bill confirmed! Updated stock for ${res.stock_updated_products} products and created ${res.products_created} new SKUs.`
      );
      setBillDraft(null);
      await loadDashboardData(session.access_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bill confirmation failed");
    } finally {
      setBusy(false);
    }
  }

  if (!session) {
    return (
      <main className="container">
        <header className="hero">
          <h1>ShopPulse AI</h1>
          <p>Multi-Tenant Retail Intelligence &amp; Document AI</p>
        </header>

        <section className="card">
          <div className="tabs">
            <button
              className={mode === "signup" ? "active" : ""}
              onClick={() => setMode("signup")}
              type="button"
            >
              Create Store
            </button>
            <button
              className={mode === "login" ? "active" : ""}
              onClick={() => setMode("login")}
              type="button"
            >
              Sign In
            </button>
          </div>

          <form onSubmit={handleAuth} className="stack">
            {mode === "signup" && (
              <>
                <label>
                  Your Name
                  <input
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Zara Malik"
                  />
                </label>
                <label>
                  Business Name
                  <input
                    required
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                    placeholder="Aura & Thread Boutique"
                  />
                </label>
                <label>
                  Store Vertical
                  <select
                    value={vertical}
                    onChange={(e) => setVertical(e.target.value as Vertical)}
                  >
                    <option value="boutique">Apparel Boutique</option>
                    <option value="mobile_shop">Mobile &amp; Accessories Shop</option>
                    <option value="bakery_grocery">Bakery &amp; Neighborhood Grocery</option>
                  </select>
                </label>
              </>
            )}
            <label>
              Email
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="owner@shop.com"
              />
            </label>
            <label>
              Password
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Min 8 characters"
              />
            </label>
            {error && <p className="error">{error}</p>}
            <button disabled={busy} type="submit" className="primary">
              {busy ? "Please wait..." : mode === "signup" ? "Create Isolated Store" : "Sign In"}
            </button>
          </form>
        </section>
      </main>
    );
  }

  return (
    <main className="container">
      <header className="topbar">
        <div>
          <h2>{session.org_name}</h2>
          <span className="badge">
            {VERTICAL_LABELS[vertical]} · Role: {session.role}
          </span>
        </div>
        <div className="topbar-right">
          <span className="timer">
            Onboarding:{" "}
            {onboarding?.status === "completed"
              ? `${onboarding.duration_seconds ?? 0}s`
              : `${elapsedSec}s`}
          </span>
          <button
            type="button"
            onClick={() => {
              setSession(null);
              setOnboarding(null);
              setSummary(null);
              setStep(1);
            }}
          >
            Sign Out
          </button>
        </div>
      </header>

      {error && <p className="error">{error}</p>}

      {step < 4 ? (
        <section className="card">
          <div className="stepper">Step {step} of 3</div>
          {step === 1 && (
            <div className="stack">
              <h3>1. Confirm Store Profile</h3>
              <label>
                Organization Name
                <input value={orgName} onChange={(e) => setOrgName(e.target.value)} />
              </label>
              <label>
                Retail Vertical
                <select value={vertical} onChange={(e) => setVertical(e.target.value as Vertical)}>
                  <option value="boutique">Apparel Boutique</option>
                  <option value="mobile_shop">Mobile &amp; Accessories Shop</option>
                  <option value="bakery_grocery">Bakery &amp; Neighborhood Grocery</option>
                </select>
              </label>
              <label>
                Currency
                <input value={currency} onChange={(e) => setCurrency(e.target.value)} />
              </label>
              <button disabled={busy} className="primary" onClick={handleStep1} type="button">
                Start Timer &amp; Continue
              </button>
            </div>
          )}

          {step === 2 && (
            <div className="stack">
              <h3>2. Team &amp; Role-Based Access</h3>
              <form onSubmit={handleInviteStaff} className="inline-form">
                <input
                  placeholder="Staff Name"
                  value={staffName}
                  onChange={(e) => setStaffName(e.target.value)}
                />
                <input
                  type="email"
                  placeholder="staff@shop.com"
                  value={staffEmail}
                  onChange={(e) => setStaffEmail(e.target.value)}
                />
                <select
                  value={staffRole}
                  onChange={(e) => setStaffRole(e.target.value as "manager" | "staff")}
                >
                  <option value="staff">Staff / Cashier</option>
                  <option value="manager">Manager</option>
                </select>
                <button disabled={busy} type="submit">
                  Invite
                </button>
              </form>
              {staffAdded.length > 0 && <p className="muted">Added: {staffAdded.join(", ")}</p>}
              <button className="primary" onClick={() => setStep(3)} type="button">
                Continue to Store Data
              </button>
            </div>
          )}

          {step === 3 && (
            <div className="stack">
              <h3>3. Load Synthetic Store Data</h3>
              <p>
                Populate your isolated tenant with 110 products, 520 customers, 6 months of sales,
                and 36 supplier bills for <strong>{VERTICAL_LABELS[vertical]}</strong>.
              </p>
              <button
                disabled={busy}
                className="primary"
                onClick={handleSeedAndFinish}
                type="button"
              >
                {busy ? "Seeding Store..." : "Load Demo Store & Open Dashboard"}
              </button>
            </div>
          )}
        </section>
      ) : (
        <section className="stack">
          {seedInfo && <div className="banner">{seedInfo}</div>}
          {importMsg && <div className="banner">{importMsg}</div>}

          <nav className="nav-pills">
            <button className={tab === "overview" ? "active" : ""} onClick={() => setTab("overview")} type="button">
              Overview &amp; P&amp;L
            </button>
            <button className={tab === "import" ? "active" : ""} onClick={() => setTab("import")} type="button">
              Document AI &amp; Imports
            </button>
            <button className={tab === "forecasts" ? "active" : ""} onClick={() => setTab("forecasts")} type="button">
              Forecasts &amp; Stock
            </button>
            <button className={tab === "segments" ? "active" : ""} onClick={() => setTab("segments")} type="button">
              RFM &amp; Offers
            </button>
          </nav>

          {tab === "overview" && summary && pnl && (
            <div className="stack">
              <div className="grid">
                <div className="kpi">
                  <span>6M Revenue</span>
                  <strong>${pnl.total_revenue.toLocaleString()}</strong>
                </div>
                <div className="kpi">
                  <span>Gross Profit</span>
                  <strong>${pnl.gross_profit.toLocaleString()}</strong>
                </div>
                <div className="kpi">
                  <span>Net Profit ({pnl.net_margin_pct}%)</span>
                  <strong>${pnl.net_profit.toLocaleString()}</strong>
                </div>
                <div className="kpi">
                  <span>Confirmed Bills</span>
                  <strong>${pnl.confirmed_bills_expense.toLocaleString()}</strong>
                </div>
                <div className="kpi">
                  <span>Products / Customers</span>
                  <strong>
                    {summary.products_count} / {summary.customers_count}
                  </strong>
                </div>
                <div className="kpi">
                  <span>Low Stock Alerts</span>
                  <strong>{forecasts?.low_stock_alerts.length ?? summary.low_stock_count}</strong>
                </div>
              </div>

              {forecasts && (
                <div className="two-col">
                  <div className="card">
                    <h4>Top Products (6M Revenue)</h4>
                    <ul className="list">
                      {forecasts.top_products.slice(0, 5).map((p) => (
                        <li key={p.product_id}>
                          <span>{p.name}</span>
                          <strong>${p.revenue_6m.toLocaleString()}</strong>
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div className="card">
                    <h4>Slow-Moving Products</h4>
                    <ul className="list">
                      {forecasts.slow_products.slice(0, 5).map((p) => (
                        <li key={p.product_id}>
                          <span>{p.name}</span>
                          <span className="muted">
                            {p.total_sold_6m} sold · {p.stock_qty} in stock
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}
            </div>
          )}

          {tab === "import" && (
            <div className="stack">
              <div className="card stack">
                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={useLlm}
                    onChange={(e) => setUseLlm(e.target.checked)}
                  />
                  Use Cloud Vision/LLM (Gemini/Groq) when available (off = local Tesseract OCR)
                </label>

                <div className="two-col">
                  <div>
                    <h4>1. Catalogue Import (CSV / Excel)</h4>
                    <input
                      type="file"
                      accept=".csv,.xlsx"
                      onChange={(e) => e.target.files?.[0] && handleCatalogFile(e.target.files[0], "sheet")}
                    />
                  </div>
                  <div>
                    <h4>2. Price-List Photo → Products</h4>
                    <input
                      type="file"
                      accept="image/*"
                      onChange={(e) => e.target.files?.[0] && handleCatalogFile(e.target.files[0], "image")}
                    />
                  </div>
                </div>

                {stagedRows.length > 0 && (
                  <div className="stack">
                    <h4>Staged Preview ({stagedRows.length} rows)</h4>
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>SKU</th>
                            <th>Name</th>
                            <th>Price</th>
                            <th>Stock</th>
                            <th>Action</th>
                          </tr>
                        </thead>
                        <tbody>
                          {stagedRows.slice(0, 15).map((r, i) => (
                            <tr key={`${r.sku}-${i}`}>
                              <td>{r.sku}</td>
                              <td>
                                <input
                                  value={r.name}
                                  onChange={(e) => {
                                    const next = [...stagedRows];
                                    next[i] = { ...r, name: e.target.value };
                                    setStagedRows(next);
                                  }}
                                />
                              </td>
                              <td>${r.price}</td>
                              <td>{r.stock_qty}</td>
                              <td>{r.duplicate_of_id ? "Update (Dup)" : r.action}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <button disabled={busy} className="primary" onClick={handleCommitCatalog} type="button">
                      Commit Catalogue Import
                    </button>
                  </div>
                )}
              </div>

              <div className="card stack">
                <h4>3. Supplier Bill Photo → Bookkeeping &amp; Stock</h4>
                <input
                  type="file"
                  accept="image/*"
                  onChange={(e) => e.target.files?.[0] && handleBillUpload(e.target.files[0])}
                />
                {billDraft && (
                  <div className="stack">
                    <p>
                      <strong>Supplier:</strong> {billDraft.supplier} · <strong>Date:</strong>{" "}
                      {billDraft.bill_date} · <strong>Total:</strong> ${billDraft.grand_total} (
                      {billDraft.math_valid ? "Math Validated" : "Check Total"})
                    </p>
                    {billDraft.warnings.map((w, idx) => (
                      <p key={idx} className="error">
                        {w}
                      </p>
                    ))}
                    <button disabled={busy} className="primary" onClick={handleConfirmBill} type="button">
                      Confirm Bill &amp; Update Stock
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}

          {tab === "forecasts" && forecasts && (
            <div className="stack">
              <div className="card">
                <h4>Model Evaluation (WAPE — Lower is Better)</h4>
                <p>
                  Seasonal Naive WAPE: <strong>{forecasts.evaluation.seasonal_naive_wape}</strong> ·
                  ML (Eid + Sale Effects) WAPE: <strong>{forecasts.evaluation.ml_wape}</strong> ·
                  Winner: <strong>{forecasts.evaluation.winner}</strong>
                </p>
              </div>
              <div className="two-col">
                <div className="card">
                  <h4>Low Stock &amp; Reorder Alerts</h4>
                  <ul className="list">
                    {forecasts.low_stock_alerts.slice(0, 8).map((a) => (
                      <li key={a.product_id}>
                        <span>{a.name}</span>
                        <span className="error">
                          Stock {a.stock_qty} ≤ ROP {a.reorder_point} (Order {a.suggested_order_qty})
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
                <div className="card">
                  <h4>Dead Stock Alerts (45+ Days Idle)</h4>
                  <ul className="list">
                    {forecasts.dead_stock_alerts.slice(0, 8).map((d) => (
                      <li key={d.product_id}>
                        <span>{d.name}</span>
                        <span className="muted">{d.stock_qty} units idle</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          )}

          {tab === "segments" && segments && recs && (
            <div className="stack">
              <div className="grid">
                {Object.entries(segments.segment_counts).map(([seg, count]) => (
                  <div className="kpi" key={seg}>
                    <span>{seg}</span>
                    <strong>{count}</strong>
                    <small className="muted">{segments.offers_by_segment[seg]}</small>
                  </div>
                ))}
              </div>
              <div className="card">
                <h4>Recommendation Evaluation (Precision@{recs.k})</h4>
                <p>
                  Popularity Baseline:{" "}
                  <strong>{recs.evaluation.precision_at_k_popularity_baseline}</strong> ·
                  Personalized Co-Purchase:{" "}
                  <strong>{recs.evaluation.precision_at_k_personalized}</strong> (
                  {recs.evaluation.eval_baskets} held-out baskets)
                </p>
              </div>
              <div className="card">
                <h4>Frequently Bought Together</h4>
                <ul className="list">
                  {recs.frequently_bought_together.slice(0, 8).map((fbt, i) => (
                    <li key={i}>
                      <span>
                        {fbt.product_a} + {fbt.product_b}
                      </span>
                      <span className="muted">{fbt.co_occurrence_count}x · {fbt.bundle_discount_suggestion}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </section>
      )}
    </main>
  );
}
