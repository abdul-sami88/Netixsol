# Mathematical Formulation of Last-Mile Vehicle Routing (RaftarExpress Lahore)

## 1. Sets & Parameters
- **Nodes:** $V = \{0\} \cup N$, where $0$ is the dispatch hub (or $D$ for multi-depot) and $N = \{1, \dots, n\}$ are customer/pickup stops.
- **Vehicles (Riders):** $K = \{1, \dots, m\}$, each with capacity $Q_k$ (e.g., $25\text{ kg}$ for motorbikes, $120\text{ kg}$ for vans) and shift window $[S_k, E_k]$.
- **Travel Cost & Time:** Real road distance $d_{ij}$ (meters) and road travel time $\tau_{ij}$ (seconds) from OSRM / Lahore OSMnx road graph.
- **Stop Attributes:** Demand weight $w_i$, service time $s_i$, time window $[a_i, b_i]$ (e.g., `"before 1 pm"` express orders), and lateness penalty $\alpha_i$.

## 2. Decision Variables
- $x_{ijk} \in \{0, 1\}$: $1$ if rider $k$ travels directly from node $i$ to node $j$, $0$ otherwise.
- $t_{ik} \ge 0$: arrival time of rider $k$ at node $i$.
- $q_{ik} \ge 0$: cumulative parcel weight carried by rider $k$ upon leaving node $i$.
- $\ell_i \ge 0$: lateness violation at node $i$ ($\ell_i = \max(0, t_{ik} - b_i)$).

## 3. Objective Function
Minimize total road distance, soft time-window lateness, and workload imbalance across riders:
$$\min \sum_{k \in K} \sum_{i \in V} \sum_{j \in V} d_{ij} x_{ijk} + \sum_{i \in N} \alpha_i \ell_i + \lambda \left(\max_{k \in K} D_k - \min_{k \in K} D_k\right)$$
where $D_k = \sum_{i,j} d_{ij} x_{ijk}$ is rider $k$'s route distance and $\lambda \ge 0$ is the fairness span weight.

## 4. Core Constraints
1. **Visit Exactly Once:** $\sum_{k \in K} \sum_{j \in V, j \neq i} x_{ijk} = 1 \quad \forall i \in N$.
2. **Flow Conservation:** $\sum_{i \in V} x_{ijk} = \sum_{i \in V} x_{jik} \quad \forall j \in V, k \in K$.
3. **Depot Start/End & Shift Bounds:** Each rider starts at depot $0$ at $t_{0k} \ge S_k$ and returns by $E_k$.
4. **Capacity (CVRP):** $q_{jk} \ge q_{ik} + w_j - M(1 - x_{ijk})$ and $0 \le q_{ik} \le Q_k$.
5. **Time Windows (VRPTW):** $t_{jk} \ge t_{ik} + s_i + \tau_{ij} - M(1 - x_{ijk})$ and $a_i \le t_{ik} \le b_i + \ell_i$.
6. **Pickup & Delivery (PDP):** For pair $(p, d)$: same rider visits both ($\sum_j x_{pjk} = \sum_j x_{djk}$) and $t_{pk} + s_p + \tau_{pd} \le t_{dk}$.
7. **Prayer / Meal Break:** A 30-min break interval $[B_{\text{start}}, B_{\text{end}}]$ is blocked on each rider's time dimension.

## 5. VRP Variants in RaftarExpress
- **CVRP (Capacitated VRP):** Enforces the $25\text{ kg}$ motorbike weight limit.
- **VRPTW (VRP with Time Windows):** Enforces express `"before 1 pm"` and customer slot windows.
- **PDP (Pickup & Delivery Problem):** Handles C2C/restaurant pickup-then-dropoff precedence on the same rider.
- **MDVRP (Multi-Depot VRP):** Assigns orders across RaftarExpress's 7 Lahore hubs simultaneously.

## 6. Why VRP is NP-Hard
- When $m = 1$, $Q_1 = \infty$, and $[a_i, b_i] = [0, \infty)$, VRP reduces directly to the **Traveling Salesperson Problem (TSP)**, which is NP-hard (reduction from Hamiltonian Cycle).
- With $n$ stops and $m$ riders, the number of feasible assignments and permutations grows super-exponentially as $O(m^n \cdot n!)$. For 800 riders and 25,000 daily orders, exact MIP/branch-and-bound cannot finish in real time, so we use **directional/H3 batching + OR-Tools Guided Local Search (GLS)** on a rolling horizon.
