"""Projections of embeddings: vectors reduced to a few dimensions, and clustered.

    from sifti.projection import cluster, reduce

    clustering = cluster(vectors)  # labels: 0 the largest cluster, ...; -1 noise
    layout = reduce(vectors, 2, target=clustering.labels)  # clusters kept apart

Domain-free: any vectors (claims', documents', images' features). Needs
scikit-learn, UMAP for method="umap", and preferably the hdbscan package
(`pip install 'sifti[projection]'` brings all three).

Clustering uses the hdbscan package when it's installed, else scikit-learn's
HDBSCAN. Settings mean the same with either: min_samples counts as hdbscan
counts it (scikit-learn's counts the point itself, so it's passed one more).
Results may differ slightly between the two; the clustering's info says which
ran.

Results carry what produced them (method, parameters, seed, and the source's
own info when given), so a saved projection can be explained, and runs repeat:
the seed is fixed by default. (A seed makes UMAP single-threaded, so it's
slower; pass seed=None for speed when repeatability doesn't matter.)
"""

from __future__ import annotations

import importlib
import inspect
import logging
import math
import warnings
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from ._optional import require
from .i18n import tr

logger = logging.getLogger("sifti.projection")

# progress(message, fraction): what's happening, in words (capitalized, with
# its numbers, translated), and the fraction of all work done when it starts
# (0.0 to 1.0, never going backwards). sifti.progress.ProgressLog takes them.
Stage = Callable[[str, float], Any]

METHOD_NAMES = {"umap": "UMAP", "pca": "PCA"}

Method = Literal["umap", "pca"]
Backend = Literal["auto", "hdbscan", "scikit-learn"]

# UMAP's defaults, tuned for embeddings: more neighbors (15 by default) and a
# smaller minimum distance (0.1) give tighter, more separable groups, and
# cosine suits embeddings better than euclidean distance.
NEIGHBORS = 40
MIN_DIST = 0.05
METRIC = "cosine"
SEED = 42


@dataclass(frozen=True)
class Reduction:
    """Vectors as `dims` coordinates each, and what produced them."""

    coordinates: np.ndarray  # (vectors, dims)
    info: dict[str, Any]


@dataclass(frozen=True)
class Clustering:
    """A cluster for each vector, and what produced them.

    labels: 0 for the largest cluster, 1 for the next, and so on; -1 for noise
    (vectors that belong to no cluster). sizes: {label: vectors}, largest
    first, noise excluded.
    """

    labels: np.ndarray
    sizes: dict[int, int]
    info: dict[str, Any]

    @property
    def count(self) -> int:
        """How many clusters (noise isn't one)."""
        return len(self.sizes)

    @property
    def noise(self) -> int:
        """How many vectors belong to no cluster."""
        return int((self.labels == -1).sum())

    def size_of_each(self) -> np.ndarray:
        """Each vector's cluster size (0 for noise): to color or raise points
        by how big their cluster is."""
        return np.array([self.sizes.get(int(label), 0) for label in self.labels])


def reduce(
    vectors: Any,
    dims: int = 2,
    *,
    method: Method = "umap",
    metric: str = METRIC,
    neighbors: int = NEIGHBORS,
    min_dist: float = MIN_DIST,
    seed: int | None = SEED,
    target: Sequence[int] | np.ndarray | None = None,
    target_weight: float = 0.5,
    source: Mapping[str, Any] | None = None,
) -> Reduction:
    """`vectors` (one per row) as `dims` coordinates each.

    method: "umap" (neighborhoods kept: groups stay groups) or "pca"
    (directions of most variance: fast, deterministic, linear).
    target: a label per vector (-1: unlabeled), so UMAP lays the labeled
    groups out apart (semi-supervised); target_weight 0 ignores the labels,
    1 lets them dominate. This is the principled way to show clusters
    separately, rather than appending labels to the vectors.
    source: what produced the vectors (an embedding's info), kept in the
    result's info.
    """
    matrix = _matrix(vectors)
    if dims < 1:
        raise ValueError(f"dims is at least 1; got {dims}")
    if target is not None and len(target) != len(matrix):
        raise ValueError(f"{len(matrix)} vectors but {len(target)} target labels")
    info: dict[str, Any] = {
        "method": method,
        "dims": dims,
        "metric": metric,
        "seed": seed,
        "vectors": len(matrix),
        "source": dict(source) if source else None,
    }
    if method == "umap":
        coordinates = _umap(
            matrix,
            dims,
            metric=metric,
            neighbors=neighbors,
            min_dist=min_dist,
            seed=seed,
            target=target,
            target_weight=target_weight,
        )
        info.update(
            neighbors=min(neighbors, len(matrix) - 1),
            min_dist=min_dist,
            supervised=target is not None,
            target_weight=target_weight if target is not None else None,
        )
    elif method == "pca":
        if target is not None:
            raise ValueError("target needs method='umap': PCA ignores labels")
        coordinates = _pca(matrix, dims, metric=metric, seed=seed)
    else:
        raise ValueError(f"method is 'umap' or 'pca'; got {method!r}")
    return Reduction(np.asarray(coordinates, dtype=float), info)


def cluster(
    vectors: Any,
    *,
    reduce_to: int | None = 10,
    reduce_with: Method = "umap",
    metric: str = METRIC,
    neighbors: int = NEIGHBORS,
    min_dist: float = MIN_DIST,
    min_cluster_size: int = 3,
    min_samples: int = 1,
    epsilon: float = 0.15,
    selection: Literal["leaf", "eom"] = "leaf",
    outlier_passes: int = 1,
    max_cluster_size: int | None = None,
    backend: Backend = "auto",
    seed: int | None = SEED,
    progress: Stage | None = None,
    source: Mapping[str, Any] | None = None,
) -> Clustering:
    """Clusters of `vectors` (one per row), by HDBSCAN.

    1. Reduce to `reduce_to` dimensions first (None: cluster the vectors as
       they are). Density-based clustering works poorly in hundreds of
       dimensions; 10 to 50 suit embeddings.
    2. HDBSCAN: min_cluster_size, min_samples, epsilon (clusters closer than
       this merge), and selection ("leaf": many fine clusters; "eom": fewer,
       broader ones).
    3. Outlier passes: noise is clustered again, on its own, up to
       `outlier_passes` times; what's still noise after that stays noise.
    4. Clusters over max_cluster_size are split by k-means into enough parts
       that each fits (more or less; k-means doesn't promise equal parts).
    5. Labels renumbered by size: 0 is the largest cluster.

    backend: the HDBSCAN library. "auto" uses the hdbscan package when it's
    installed, else scikit-learn's; name one to get the same results on every
    machine (naming "hdbscan" where it's missing is an error, not a fallback).
    progress(message, fraction) is told when each stage starts: messages
    like "Clustering 1,234 points (HDBSCAN, leaf)", for a ProgressLog.
    """
    matrix = _matrix(vectors)
    report = progress or (lambda stage, fraction: None)
    points = matrix
    reduction_info = None
    if reduce_to and reduce_to < matrix.shape[1]:
        report(
            tr(
                "Reducing {count} vectors from {source} to {target} dimensions "
                "({method})",
                count=len(matrix),
                source=matrix.shape[1],
                target=reduce_to,
                method=METHOD_NAMES[reduce_with],
            ),
            0.0,
        )
        reduction = reduce(
            matrix,
            reduce_to,
            method=reduce_with,
            metric=metric,
            neighbors=neighbors,
            min_dist=min_dist,
            seed=seed,
        )
        points, reduction_info = reduction.coordinates, reduction.info
    backend = hdbscan_backend(backend)
    options = {
        "min_cluster_size": min_cluster_size,
        "min_samples": min_samples,
        "epsilon": epsilon,
        "selection": selection,
        "backend": backend,
    }
    report(
        tr(
            "Clustering {count} points (HDBSCAN, {selection})",
            count=len(points),
            selection=selection,
        ),
        0.5,
    )
    labels = _hdbscan(points, **options)
    first_pass_noise = int((labels == -1).sum())
    for done in range(outlier_passes):
        unclustered = int((labels == -1).sum())
        if unclustered <= min_cluster_size:
            break  # too few to form a cluster: nothing to try
        report(
            tr("Re-clustering {count} unclustered points", count=unclustered),
            0.7 + 0.1 * done / max(outlier_passes, 1),
        )
        labels, found = _cluster_outliers(points, labels, **options)
        if not found:
            break  # nothing more to find: later passes would find nothing too
    split = 0
    if max_cluster_size:
        oversized = sum(
            1
            for size in Counter(labels[labels != -1]).values()
            if size > max_cluster_size
        )
        if oversized:
            report(
                tr(
                    "Splitting {count} clusters larger than {size}",
                    count=oversized,
                    size=max_cluster_size,
                ),
                0.85,
            )
            labels, split = _split_oversized(points, labels, max_cluster_size, seed)
    labels, sizes = _by_size(labels)
    report(
        tr(
            "Found {clusters} clusters ({noise} points unclustered)",
            clusters=len(sizes),
            noise=int((labels == -1).sum()),
        ),
        1.0,
    )
    clustering = Clustering(
        labels,
        sizes,
        {
            "method": "hdbscan",
            **options,
            "outlier_passes": outlier_passes,
            "max_cluster_size": max_cluster_size,
            "seed": seed,
            "vectors": len(matrix),
            "reduction": reduction_info,
            "source": dict(source) if source else None,
            "clusters": len(sizes),
            "noise": int((labels == -1).sum()),
            "noise_before_outlier_passes": first_pass_noise,
            "clusters_split": split,
        },
    )
    logger.info(
        "clustered %d vectors: %d clusters, %d noise, largest %d",
        len(matrix),
        clustering.count,
        clustering.noise,
        max(sizes.values(), default=0),
    )
    return clustering


# ----------------------------------------------------------------- internals


def _matrix(vectors: Any) -> np.ndarray:
    matrix = np.asarray(vectors, dtype=float)
    if matrix.ndim != 2:
        raise ValueError(f"vectors are rows of a matrix; got shape {matrix.shape}")
    if len(matrix) < 2:
        raise ValueError("at least 2 vectors are needed")
    return matrix


def _umap(
    matrix: np.ndarray,
    dims: int,
    *,
    metric: str,
    neighbors: int,
    min_dist: float,
    seed: int | None,
    target: Any,
    target_weight: float,
) -> np.ndarray:
    umap = require("umap", extra="projection")
    reducer = umap.UMAP(
        n_neighbors=min(neighbors, len(matrix) - 1),  # UMAP needs fewer than n
        min_dist=min_dist,
        metric=metric,
        n_components=dims,
        random_state=seed,
        target_weight=target_weight,
        **_legacy_layout(umap.UMAP),
    )
    with warnings.catch_warnings():
        # With a seed, UMAP warns that it runs single-threaded: expected.
        warnings.filterwarnings("ignore", message=".*n_jobs.*", category=UserWarning)
        if target is None:
            return reducer.fit_transform(matrix)
        return reducer.fit_transform(matrix, y=np.asarray(target))


def _legacy_layout(reducer: Any) -> dict[str, Any]:
    """UMAP's 0.5 layout, asked for by name where UMAP offers the choice
    (compatibility_layout, from its 0.6 releases, which warn when it's left
    unset that their default will change): the same layouts as before, the
    same for a seed, and no warning. Older UMAPs have only that layout."""
    import inspect

    try:
        accepted = inspect.signature(reducer).parameters
    except (TypeError, ValueError):  # no signature to read: ask for nothing
        return {}
    return {"compatibility_layout": True} if "compatibility_layout" in accepted else {}


def _pca(matrix: np.ndarray, dims: int, *, metric: str, seed: int | None) -> Any:
    decomposition = require("sklearn.decomposition", extra="projection")
    if metric == "cosine":
        # Unit rows: euclidean distances between them follow cosine distances.
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        matrix = matrix / np.where(norms == 0, 1, norms)
    most = min(matrix.shape)
    if dims > most:
        raise ValueError(f"PCA gives at most {most} dims for these vectors")
    return decomposition.PCA(n_components=dims, random_state=seed).fit_transform(matrix)


def hdbscan_backend(preferred: Backend = "auto") -> str:
    """Which library clusters: the one named, or for "auto", "hdbscan" when
    it's installed, else "scikit-learn"."""
    if preferred == "scikit-learn":
        return preferred
    try:
        importlib.import_module("hdbscan")
    except ImportError:
        if preferred == "hdbscan":
            raise ImportError(
                "backend='hdbscan' needs the hdbscan package "
                "(pip install 'sifti[projection]')",
            ) from None
        return "scikit-learn"
    if preferred not in ("auto", "hdbscan"):
        raise ValueError(
            f"backend is 'auto', 'hdbscan', or 'scikit-learn'; got {preferred!r}",
        )
    return "hdbscan"


def _hdbscan(
    points: np.ndarray,
    *,
    min_cluster_size: int,
    min_samples: int,
    epsilon: float,
    selection: str,
    backend: str,
) -> np.ndarray:
    """HDBSCAN's labels (-1: noise); all noise when too few points to cluster.
    min_samples as the hdbscan package counts it, whichever library runs."""
    if len(points) <= max(min_cluster_size, min_samples + 1):
        return np.full(len(points), -1, dtype=int)
    options: dict[str, Any] = {
        "min_cluster_size": min_cluster_size,
        "cluster_selection_epsilon": epsilon,
        "cluster_selection_method": selection,
    }
    if backend == "hdbscan":
        library = importlib.import_module("hdbscan")
        labels = library.HDBSCAN(min_samples=min_samples, **options).fit_predict(points)
        return np.asarray(labels, dtype=int)
    cluster_module = require("sklearn.cluster", extra="projection")
    # scikit-learn counts the point itself among its min_samples neighbors.
    options["min_samples"] = min_samples + 1
    if "copy" in inspect.signature(cluster_module.HDBSCAN).parameters:
        options["copy"] = True  # leave the caller's points alone (and say so)
    try:
        labels = cluster_module.HDBSCAN(**options).fit_predict(points)
    except TypeError as error:
        if not epsilon:
            raise
        raise RuntimeError(
            "scikit-learn's HDBSCAN failed in its epsilon search (an internal "
            "error of this scikit-learn version with this NumPy); install the "
            "hdbscan package (pip install 'sifti[projection]'), or cluster "
            "with epsilon=0",
        ) from error
    return np.asarray(labels, dtype=int)


def _cluster_outliers(
    points: np.ndarray,
    labels: np.ndarray,
    **options: Any,
) -> tuple[np.ndarray, int]:
    """Noise clustered again on its own: new clusters numbered after every
    existing label, and what's still noise kept as noise. How many new
    clusters were found."""
    outliers = np.flatnonzero(labels == -1)
    if len(outliers) <= options["min_cluster_size"]:
        return labels, 0
    found = _hdbscan(points[outliers], **options)
    placed = found != -1
    if not placed.any():
        return labels, 0
    labels = labels.copy()
    labels[outliers[placed]] = found[placed] + labels.max() + 1
    return labels, len(set(found[placed]))


def _split_oversized(
    points: np.ndarray,
    labels: np.ndarray,
    max_cluster_size: int,
    seed: int | None,
) -> tuple[np.ndarray, int]:
    """Clusters over max_cluster_size split by k-means into ceil(size / max)
    parts, each part numbered after every existing label. How many were split."""
    cluster_module = require("sklearn.cluster", extra="projection")
    labels = labels.copy()
    split = 0
    for label, size in sorted(Counter(labels[labels != -1]).items()):
        if size <= max_cluster_size:
            continue
        members = np.flatnonzero(labels == label)
        parts = math.ceil(size / max_cluster_size)  # at least 2, as size > max
        assignment = cluster_module.KMeans(
            n_clusters=parts,
            n_init=10,
            random_state=seed,
        ).fit_predict(points[members])
        labels[members] = assignment + labels.max() + 1
        split += 1
    return labels, split


def _by_size(labels: np.ndarray) -> tuple[np.ndarray, dict[int, int]]:
    """Labels renumbered by cluster size, largest first (ties by original
    label, so the order is deterministic); noise stays -1."""
    counts = Counter(int(label) for label in labels if label != -1)
    order = sorted(counts, key=lambda label: (-counts[label], label))
    renumber = {old: new for new, old in enumerate(order)}
    renumbered = np.array(
        [renumber.get(int(label), -1) for label in labels],
        dtype=int,
    )
    return renumbered, {renumber[old]: counts[old] for old in order}
