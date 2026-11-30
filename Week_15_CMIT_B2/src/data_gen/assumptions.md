# RaftarExpress Synthetic Data Assumptions (60-Day Lahore Simulation)

All data is **100% synthetic** and anchored to **OpenStreetMap** road/landmark geometry for Lahore. No real customer PII is used.

## 1. Fleet & Hub Topology
- **Total Riders:** 800 active riders distributed across 7 Lahore dispatch hubs (`HUB-01` Gulberg Central through `HUB-07` Cantt/Cavalry).
- **Vehicle Mix:** 90% motorbikes (agile in narrow streets, avg base speed 28 km/h), 10% delivery vans (bulk/DHA/Gulberg, avg base speed 24 km/h).
- **Shifts:** Morning (08:00–16:00, 42%), Evening (15:00–23:00, 46%), Night/Split (18:00–02:00, 12%).

## 2. Order Volume & Temporal Peaks (60 Days, ~25,000 orders/day base)
- **Normal Weekday:** ~24,500 orders/day; **Weekend (Fri–Sun):** +12% uplift.
- **Intraday Peaks (Normal Days):**
  - **Lunch Peak (12:00–14:30):** ~1.8× hourly baseline.
  - **Dinner Peak (19:00–22:00):** ~2.2× hourly baseline.
- **Ramadan Regime (Days 15–44):**
  - Daytime (09:00–15:30) drops by ~45%.
  - **Pre-Iftar Surge (16:30–19:00):** ~3.1× baseline, creating acute rider supply deficits.
  - **Post-Tarawih / Sehri (22:00–01:00):** ~1.6× baseline.
- **Rain Days (8 randomly selected monsoon/rain days):**
  - Order demand +15% (indoor ordering), road speed drops by 30–40% (travel-time multiplier `1.42×`).
- **Sale Days (Days 11, 25, 40, 55 — Payday / Mega Sale):**
  - +45% order volume across all zones, pushing rider utilization >92% at peak hours.

## 3. Spatial & Road Network Assumptions
- Orders are distributed across 12 major Lahore zones weighted by commercial/residential density (`Gulberg III`, `Johar Town`, `DHA Phase 5/6`, `Model Town`, `Walled City`, `Ichhra`, `Cantt`, `Bahria Town`, `Garden Town`, `Township`, `Shahdara`).
- **Circuity (Road vs Straight-Line):** Modeled per zone (`1.28×` in planned grid zones like DHA/Bahria up to `1.62×` in Walled City/Ichhra).
- **Zone Congestion Multipliers:** Range from `1.05×` (Bahria Town) to `1.55×` (Walled City) and `1.48×` (Ichhra).

## 4. SLA & COD Refusal Behaviour
- **Target Delivery SLA:** 45 minutes from order creation (`is_late = actual_delivery_min > 45`).
- **Payment Split:** 78% Cash-on-Delivery (COD), 22% Prepaid.
- **COD Refusal Model:** Logistic function of:
  - Zone base refusal rate (`4.0%` in DHA Phase 6 up to `12.0%` in Shahdara / `11.5%` in Walled City).
  - **Lateness penalty:** Orders >15 min past SLA see +8% to +16% absolute increase in COD refusal probability.
  - **Ticket size:** High-value COD (> PKR 5,000) carries +3.5% refusal risk.
  - **Weather:** Rain days add +2.5% refusal risk due to damaged packaging / delays.
