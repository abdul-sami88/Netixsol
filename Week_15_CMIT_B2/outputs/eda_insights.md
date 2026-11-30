# RaftarExpress Lahore — Day 1 Geospatial EDA Insights

1. **Order Heatmaps (`map_order_heatmap.html`):**
   - Demand is heavily concentrated in **Gulberg III, Johar Town, and DHA Phase 5**, with top H3 Res-8 hexagons generating >10× the volume of outer-ring cells.
   - *Action:* Pre-stage overflow riders in top-decile H3 Res-8 cells rather than keeping all 800 riders anchored at the 7 static hubs.

2. **Delivery Time by Area (`chart_delivery_time_by_area.png`):**
   - **Ichhra** has the highest mean delivery time (**40.8 min**, 33.5% late > 45 min), whereas **Bahria Town** averages **23.9 min**.
   - *Action:* Replace flat-speed ETA assumptions with zone-level road-network congestion multipliers.

3. **Late & COD Refusal Hotspots (`map_late_and_refusal_hotspots.html`):**
   - **Walled City, Shahdara, and Ichhra** exhibit compounded risk: narrow-street congestion drives late deliveries, which directly spikes COD refusal rates (>11%).
   - *Action:* Enforce prepaid/OTP confirmation for high-value COD orders (> PKR 5,000) in top-25 refusal H3 cells and deploy nimble bike-only micro-hubs.

4. **Rider Utilisation (`chart_rider_utilisation.png`):**
   - Average fleet utilisation is **99.0%**, but surges to **142.1%** on Sale Days, saturating HUB-01 (Gulberg) and HUB-03 (Johar Town).
   - *Action:* Introduce dynamic cross-hub boundary flexing when a hub exceeds 90% utilisation.

5. **Supply vs Demand at Peaks (`chart_supply_vs_demand_peaks.png`):**
   - There are **56 regime-hour slots** where hourly demand exceeds active rider capacity — most acutely during **Ramadan Pre-Iftar (17:00–19:00)** and **Sale Day Dinner Peaks (19:00–21:00)**.
   - *Action:* Shift 15–20% of morning-shift riders into a staggered 16:00–22:00 peak-bridge shift during Ramadan and Sale Days.
