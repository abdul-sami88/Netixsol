# RaftarExpress Lahore — Real A/B Test Design (Switchback Hub-Day Experiment)

## 1. Why Switchback / Hub-Cluster Randomization?
Standard order-level A/B testing violates **SUTVA** (network spillover): if Treatment orders share the same 800-rider pool with Control orders, faster Treatment routing steals rider capacity from Control. We therefore randomize at the **Hub × Day** (or **4-hour time-block**) level across all 7 Lahore hubs.

## 2. Experiment Structure
- **Unit of Randomization:** `(Hub_ID, 4-hour Block)` — e.g., 7 hubs × 4 blocks/day × 14 days = **392 cluster-blocks** (196 Control, 196 Treatment).
- **Control:** Current ops (Rider-chosen / Greedy dispatch, naive OSRM ETA, t=0 rider dispatch, no COD gate).
- **Treatment:** Full RaftarExpress AI Platform (LightGBM ETA + Quantile range, Prep-time hold, OR-Tools VRP, COD Risk OTP gate).

## 3. Metrics & Statistical Power
- **Primary Metrics:** `km / order` (target MDE ≥ 15% reduction), `On-Time %` (target MDE ≥ +4.0 pp).
- **Guardrail Metrics:** `COD Refusal %` (must not rise), `Customer Complaint Rate` (< 1.5%), `Rider Earnings / Hour` (must stay ≥ Control).
- **Sample Size:** With 196 blocks/arm (α = 0.05, power = 80%, intra-hub correlation ρ = 0.08), a 14-day trial detects a **≥ 3.2% shift in On-Time %** and **≥ 8% shift in km/order**.
