# RaftarExpress Lahore — Automatic Daily Operations Brief (Day 60 vs. Day 59)

- **Data Source:** `postgresql_postgis`
- **STATUS: All hubs within normal SLA (< 10% late).**
- **Today (Day 60):** 28,029 orders | Late Rate: **6.34%** (+0.03 pp vs. Day 59) | COD Refusal: **5.53%**
- **Yesterday (Day 59):** 25,207 orders | Late Rate: **6.31%** | COD Refusal: **5.5%**
- **Platform Impact (Measured):**
  - **ETA Model (LightGBM):** 6.176 min MAE
  - **Prep-Time Hold:** 9.82 min rider wait saved/order
  - **OR-Tools Balanced VRP:** 62.92% fewer km vs. Rider-Chosen baseline
