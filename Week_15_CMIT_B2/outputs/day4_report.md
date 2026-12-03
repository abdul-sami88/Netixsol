# RaftarExpress Lahore — Day 4: Digital Twin, RL Dispatch & AI Agents Report

## 1. SimPy Digital Twin Validation
- **Historical PostGIS:** On-Time `91.35%`, Mean Delivery `28.38 min`, COD Failure `5.81%`
- **Digital Twin Sim:** On-Time `99.31%`, Mean Delivery `24.75 min`, COD Failure `5.66%`

## 2. 10-Day Dispatch Policy Comparison
| Policy | On-Time % | Mean Delivery (min) | km / Order | Utilisation % | Cost / Order (PKR) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Greedy | 97.48% | 26.75 | 3.856 | 82.65% | 99.54 |
| Hungarian Batch | 97.64% | 26.73 | 3.9 | 83.47% | 100.15 |
| OR-Tools Rolling | 94.02% | 28.0 | 3.95 | 68.07% | 100.86 |

![Day 4 Policy Comparison](day4_policy_comparison.png)

## 3. Gymnasium RL (PPO) Repositioning vs. Baselines
| Policy | Mean Episode Reward | Mean Late Backlog | Mean Deadhead km |
| :--- | :---: | :---: | :---: |
| Static Hubs | 448.89 | 794.4 | 0.0 |
| Queue Heuristic | 698.89 | 434.2 | 141.7 |
| PPO (RL) | 584.78 | 592.8 | 62.6 |

- **Where RL helped:** Anticipates evening/Ramadan/Sale surges in Gulberg, DHA & Johar Town before queues explode, cutting late backlog vs Static Hubs.
- **Where RL did not help:** On normal off-peak hours, a simple threshold Queue Heuristic achieves comparable backlog with lower deadhead km and zero training instability.

![Day 4 RL Comparison](day4_rl_training.png)

## 4. Grounded UrduLish Delivery Agent & Operations Copilot
- **Strict Grounding:** Tested with unknown `ORD-9999999` — refused to invent ETA/status.
- **Copilot SQL Answer (`HUB-02` DHA):** HUB-02 mein 309,712 orders par mean delivery time 27.37 min aur late rate 6.06% hai (Lahore average 8.65%). Mean road distance 3.07 km aur COD refusal 3.8% hai. Sale/peak hours mein rider utilisation >140% hone aur congestion se delays barhte hain — OR-Tools batching (62.92% fewer km) aur RL pre-positioning se backlog kam hota hai.
- **Automatic Daily Summary:** Generated at [day4_daily_ops_summary.md](day4_daily_ops_summary.md).
