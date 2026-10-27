"""Correlation clustering (Phase-03 §4).

Symbols are grouped by the standard metric distance d = sqrt(2 (1 - rho)),
which turns correlation into a proper Euclidean distance on the unit sphere.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform


class ClusterEngine:
    """Hierarchical clustering with a deterministic tie-break on symbol order."""

    @staticmethod
    def union_find_labels(corr: pd.DataFrame, threshold: float = 0.6) -> pd.Series:
        """Threshold graph + Union-Find, canonical labels by first appearance.

        M1 needs a cluster id it can reproduce bar by bar inside MQL5; a dendrogram
        cut is not stable enough for that. Labels are assigned in symbol order so
        the result does not depend on union order.
        """
        symbols = list(corr.index)
        n = len(symbols)
        if n == 0:
            return pd.Series(dtype=int, name="cluster")
        parent = list(range(n))

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        values = corr.to_numpy(dtype=float)
        for i in range(n):
            for j in range(i + 1, n):
                if abs(values[i, j]) >= threshold:
                    root_i, root_j = find(i), find(j)
                    if root_i != root_j:
                        parent[max(root_i, root_j)] = min(root_i, root_j)

        labels: dict[int, int] = {}
        out = []
        for i in range(n):
            root = find(i)
            if root not in labels:
                labels[root] = len(labels) + 1
            out.append(labels[root])
        return pd.Series(out, index=symbols, name="cluster")

    @staticmethod
    def distance_matrix(corr: pd.DataFrame) -> pd.DataFrame:
        values = np.clip(corr.to_numpy(dtype=float), -1.0, 1.0)
        distance = np.sqrt(2.0 * (1.0 - values))
        np.fill_diagonal(distance, 0.0)
        return pd.DataFrame(distance, index=corr.index, columns=corr.columns)

    @staticmethod
    def cluster(corr: pd.DataFrame, threshold: float = 0.6, method: str = "average") -> pd.Series:
        """Cut the dendrogram at ``1 - threshold`` and return symbol -> cluster id."""
        symbols = list(corr.index)
        if len(symbols) < 2:
            return pd.Series({symbols[0]: 1} if symbols else {}, name="cluster")
        distance = ClusterEngine.distance_matrix(corr)
        condensed = squareform(distance.to_numpy(), checks=False)
        tree = linkage(condensed, method=method)
        labels = fcluster(tree, t=1.0 - threshold, criterion="distance")
        return pd.Series(labels, index=symbols, name="cluster").sort_index()

    @staticmethod
    def cluster_summary(corr: pd.DataFrame, labels: pd.Series) -> pd.DataFrame:
        rows = []
        for cluster_id, members in labels.groupby(labels).groups.items():
            members = list(members)
            if len(members) < 2:
                mean_rho = np.nan
            else:
                block = corr.loc[members, members].to_numpy()
                mask = ~np.eye(len(members), dtype=bool)
                mean_rho = float(block[mask].mean())
            rows.append({"cluster": cluster_id, "size": len(members), "members": ", ".join(members), "mean_rho": mean_rho})
        return pd.DataFrame(rows).sort_values(["size", "cluster"], ascending=[False, True])
