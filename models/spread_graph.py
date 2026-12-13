"""
AyuOra - Cluster & Spread Graph (Step 4: Spatial Outbreak Modeling)

Builds a geographic adjacency graph over hex cells and models disease
spillover between neighboring cells using a gravity model.

Pure Python + networkx + numpy/pandas only (no h3, no sklearn C extensions).

Pipeline:
  1. Load zone_info.csv (cell id, lat, lng, population, ...).
  2. Build a networkx Graph: nodes = hex cells, edges = geographic
     adjacency (centroid distance within ~1.5x hex spacing).
  3. Edge weights via a gravity model:
         w_ij = (pop_i * pop_j) / distance_ij^2
     then normalized so outgoing weights from each node sum to 1.
  4. predict_spillover(affected_cells, graph, weights) -> neighbors at risk,
     ranked by spillover probability.
  5. find_clusters(alert_cells, graph) -> connected components of alert cells
     (outbreak clusters).
  6. main() -> loads data, builds graph, prints cluster info + spillover
     predictions, saves outputs to models/output/.

Run:  python models/spread_graph.py
"""

import os
import json
import math
import numpy as np
import pandas as pd
import networkx as nx

DATA_DIR = os.path.join("data", "clean")
OUT_DIR = os.path.join("models", "output")
os.makedirs(OUT_DIR, exist_ok=True)

# Hex spacing used when generating the grid (~2500 m). Two cells are
# considered adjacent if their centroids are within ~1.5x this spacing.
HEX_SPACING_M = 2500.0
ADJACENCY_THRESHOLD_M = 1.5 * HEX_SPACING_M  # ~3750 m

# Approx meters per degree of latitude / longitude at Mumbai's latitude.
LAT_M_PER_DEG = 111320.0


def haversine_m(lat1, lng1, lat2, lng2):
    """
    Great-circle distance between two lat/lng points in meters.
    """
    # Convert degrees to radians
    lat1, lng1, lat2, lng2 = map(math.radians, [lat1, lng1, lat2, lng2])

    dlat = lat2 - lat1
    dlng = lng2 - lng1

    a = (math.sin(dlat / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2)
    c = 2 * math.asin(math.sqrt(a))

    # Earth radius in meters
    earth_radius_m = 6_371_000.0
    return earth_radius_m * c


def load_zones(path=None):
    """
    Load zone_info.csv and return a DataFrame with columns:
    h3_cell, lat, lng, population, elderly_share, hospital_beds.
    """
    if path is None:
        path = os.path.join(DATA_DIR, "zone_info.csv")
    zones = pd.read_csv(path)
    zones["h3_cell"] = zones["h3_cell"].astype(str)
    return zones


def build_graph(zones, threshold_m=ADJACENCY_THRESHOLD_M):
    """
    Build a networkx Graph where:
      - Nodes = hex cells (with lat/lng/population stored as node attrs).
      - Edges = geographic adjacency: two cells are neighbors if their
        centroid distance is within threshold_m (~1.5x hex spacing).

    Returns the Graph and a dict of edge weights keyed by (u, v).
    """
    G = nx.Graph()

    # Add nodes with attributes
    for _, row in zones.iterrows():
        cell = str(row["h3_cell"])
        G.add_node(
            cell,
            lat=float(row["lat"]),
            lng=float(row["lng"]),
            population=int(row["population"]),
            elderly_share=float(row["elderly_share"]),
            hospital_beds=int(row["hospital_beds"]),
        )

    cells = list(G.nodes())
    coords = {c: (G.nodes[c]["lat"], G.nodes[c]["lng"]) for c in cells}

    # Add edges between geographically adjacent cells
    for i in range(len(cells)):
        for j in range(i + 1, len(cells)):
            c1, c2 = cells[i], cells[j]
            lat1, lng1 = coords[c1]
            lat2, lng2 = coords[c2]
            dist = haversine_m(lat1, lng1, lat2, lng2)
            if dist <= threshold_m:
                G.add_edge(c1, c2, distance=dist)

    return G


def compute_gravity_weights(G):
    """
    Compute gravity-model edge weights:
        w_ij = (pop_i * pop_j) / distance_ij^2

    Then normalize so that, for each node, the sum of outgoing edge
    weights equals 1 (a proper probability distribution over neighbors).

    Returns a dict keyed by (u, v) -> normalized weight.
    """
    raw_weights = {}
    for u, v, data in G.edges(data=True):
        pop_u = G.nodes[u]["population"]
        pop_v = G.nodes[v]["population"]
        dist = data["distance"]
        # Avoid division by zero (shouldn't happen for distinct cells)
        dist = max(dist, 1.0)
        raw_weights[(u, v)] = (pop_u * pop_v) / (dist ** 2)
        raw_weights[(v, u)] = raw_weights[(u, v)]  # symmetric

    # Normalize per source node so weights sum to 1
    normalized = {}
    for u in G.nodes():
        total = sum(raw_weights.get((u, nbr), 0.0) for nbr in G.neighbors(u))
        if total > 0:
            for nbr in G.neighbors(u):
                normalized[(u, nbr)] = raw_weights[(u, nbr)] / total
        else:
            # Isolated node: no outgoing weight
            for nbr in G.neighbors(u):
                normalized[(u, nbr)] = 0.0

    # Store weights back on the graph edges for convenience
    for u, v in G.edges():
        G[u][v]["weight"] = normalized.get((u, v), 0.0)

    return normalized


def predict_spillover(affected_cells, G, weights):
    """
    Given a set of affected (outbreak) cells, return neighboring cells at
    risk of spillover, ranked by spillover probability.

    Spillover probability for a neighbor cell n of an affected cell a is
    modeled as:
        P_spillover(n) = 1 - prod over affected neighbors a of (1 - w_an)
    i.e. the probability that the outbreak reaches n from at least one
    affected neighbor, assuming independent transmission along each edge.

    We also scale by the neighbor's population and elderly share (more
    people + more elderly = higher risk), then normalize to [0, 1].

    Parameters
    ----------
    affected_cells : iterable of str
        Cell IDs currently experiencing an outbreak.
    G : networkx.Graph
        The cell adjacency graph.
    weights : dict
        Normalized gravity edge weights keyed by (u, v).

    Returns
    -------
    list of dicts, each with keys:
        cell, distance_m, spillover_prob, population, elderly_share,
        hospital_beds, affected_neighbors (list)
    Sorted descending by spillover_prob.
    """
    affected = set(str(c) for c in affected_cells)

    # Candidate cells: neighbors of affected cells that are not themselves
    # affected.
    candidates = set()
    for a in affected:
        if a in G:
            for nbr in G.neighbors(a):
                if nbr not in affected:
                    candidates.add(nbr)

    results = []
    for cell in candidates:
        # Affected neighbors of this candidate cell
        affected_nbrs = [a for a in G.neighbors(cell) if a in affected]

        # Probability of spillover from at least one affected neighbor
        prob_no_spillover = 1.0
        for a in affected_nbrs:
            w = weights.get((a, cell), 0.0)
            prob_no_spillover *= (1.0 - w)
        spillover_prob = 1.0 - prob_no_spillover

        # Scale by population and elderly share (risk amplifiers)
        pop = G.nodes[cell]["population"]
        elderly = G.nodes[cell]["elderly_share"]
        risk_factor = 1.0 + math.log1p(pop / 10000.0) * 0.5 + elderly
        spillover_prob = min(1.0, spillover_prob * risk_factor)

        # Distance to nearest affected cell
        cell_lat, cell_lng = G.nodes[cell]["lat"], G.nodes[cell]["lng"]
        min_dist = min(
            haversine_m(cell_lat, cell_lng,
                        G.nodes[a]["lat"], G.nodes[a]["lng"])
            for a in affected_nbrs
        ) if affected_nbrs else float("inf")

        results.append({
            "cell": cell,
            "spillover_prob": round(spillover_prob, 4),
            "population": pop,
            "elderly_share": elderly,
            "hospital_beds": G.nodes[cell]["hospital_beds"],
            "distance_m": round(min_dist, 1),
            "affected_neighbors": affected_nbrs,
        })

    # Rank descending by spillover probability
    results.sort(key=lambda r: r["spillover_prob"], reverse=True)
    return results


def find_clusters(alert_cells, G):
    """
    Find connected components (outbreak clusters) among alert cells.

    We take the subgraph of G induced by the alert cells and compute its
    connected components. Each component is one spatial cluster of the
    outbreak.

    Parameters
    ----------
    alert_cells : iterable of str
        Cell IDs flagged as alerts (e.g., by the anomaly detector).
    G : networkx.Graph
        The cell adjacency graph.

    Returns
    -------
    list of lists, each inner list = cell IDs in one cluster.
    Sorted descending by cluster size.
    """
    alert = set(str(c) for c in alert_cells)
    # Only keep alert cells that exist in the graph
    alert_in_graph = [c for c in alert if c in G]

    if not alert_in_graph:
        return []

    subgraph = G.subgraph(alert_in_graph)
    components = list(nx.connected_components(subgraph))

    clusters = [sorted(list(comp)) for comp in components]
    clusters.sort(key=len, reverse=True)
    return clusters


def main():
    print("=" * 60)
    print("AyuOra Cluster & Spread Graph")
    print("=" * 60)

    # 1. Load zone info (with reconstructed lat/lng)
    zones = load_zones()
    print(f"[Load] {len(zones)} zones loaded from zone_info.csv")

    # 2. Build the adjacency graph
    G = build_graph(zones)
    print(f"[Graph] {G.number_of_nodes()} nodes, {G.number_of_edges()} edges "
          f"(adjacency threshold <= {ADJACENCY_THRESHOLD_M:.0f} m)")

    # 3. Compute gravity-model edge weights
    weights = compute_gravity_weights(G)
    print(f"[Weights] Computed gravity weights for {len(weights)//2} edges")

    # 4. Determine affected/alert cells.
    #    Use the outbreak ground truth's affected cells as the affected set,
    #    and the anomaly detector's daily risk scores as the alert set (if
    #    available); otherwise fall back to the ground truth affected cells.
    affected_cells = []
    alert_cells = []

    gt_path = os.path.join(DATA_DIR, "outbreak_ground_truth.json")
    if os.path.exists(gt_path):
        with open(gt_path) as f:
            ground_truth = json.load(f)
        affected_cells = [str(c) for c in ground_truth["affected_cells"]]
        print(f"[Outbreak] Affected cells (ground truth): {affected_cells}")

    risk_path = os.path.join(OUT_DIR, "daily_risk_scores.csv")
    if os.path.exists(risk_path):
        daily = pd.read_csv(risk_path)
        daily["h3_cell"] = daily["h3_cell"].astype(str)
        # Cells flagged as anomalies by either layer
        alert_mask = daily["layer1_alert"] | daily["layer2_anomaly"]
        alert_cells = sorted(set(daily.loc[alert_mask, "h3_cell"]))
        print(f"[Alerts] {len(alert_cells)} alert cells from anomaly detector")
    else:
        alert_cells = list(affected_cells)
        print(f"[Alerts] No risk scores found; using affected cells as alerts")

    # 5. Find clusters among alert cells
    clusters = find_clusters(alert_cells, G)
    print("-" * 60)
    print(f"[Clusters] {len(clusters)} outbreak cluster(s) detected:")
    for idx, cluster in enumerate(clusters, 1):
        total_pop = sum(G.nodes[c]["population"] for c in cluster)
        print(f"  Cluster {idx}: {len(cluster)} cell(s), "
              f"population ~{total_pop:,}, cells: {cluster}")

    # 6. Predict spillover from affected cells
    spillover = predict_spillover(affected_cells, G, weights)
    print("-" * 60)
    print(f"[Spillover] {len(spillover)} neighboring cell(s) at risk:")
    for idx, s in enumerate(spillover, 1):
        print(f"  {idx}. {s['cell']}  prob={s['spillover_prob']:.3f}  "
              f"pop={s['population']:,}  elderly={s['elderly_share']:.2%}  "
              f"dist={s['distance_m']:.0f}m  "
              f"affected_nbrs={s['affected_neighbors']}")

    # 7. Save outputs
    clusters_path = os.path.join(OUT_DIR, "clusters.json")
    with open(clusters_path, "w") as f:
        json.dump({"clusters": clusters, "num_clusters": len(clusters)}, f,
                  indent=2)

    spillover_path = os.path.join(OUT_DIR, "spillover_predictions.csv")
    pd.DataFrame(spillover).to_csv(spillover_path, index=False)

    # Also save graph as GraphML for visualization (Gephi/Cytoscape)
    graph_path = os.path.join(OUT_DIR, "spread_graph.graphml")
    nx.write_graphml(G, graph_path)

    print("-" * 60)
    print(f"Saved: {clusters_path}")
    print(f"Saved: {spillover_path}")
    print(f"Saved: {graph_path}")
    print("=" * 60)
    print("Step 4 complete.")


if __name__ == "__main__":
    main()
