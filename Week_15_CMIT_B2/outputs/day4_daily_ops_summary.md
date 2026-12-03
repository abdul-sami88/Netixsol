# RaftarExpress Lahore — Automatic Daily Operations Summary

- **Data Source:** `postgresql_postgis`
- **Total Orders Analyzed:** 1,718,813
- **Overall Late Rate (>45 min SLA):** 8.65%
- **Overall COD Refusal Rate:** 5.81%
- **DHA Hub (`HUB-02`) Snapshot:** 309712 orders | Mean Delivery: 27.37 min | Late: 6.06%
- **AI & OR Impact:**
  - **ETA Model (LightGBM):** 6.176 min MAE
  - **Prep-Time Dispatch Hold:** 9.82 min rider wait saved/order
  - **OR-Tools VRP:** 62.92% fewer km vs. Rider-Chosen baseline
