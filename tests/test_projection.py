"""Reducing and clustering vectors: real scikit-learn on known groups, UMAP
through a stand-in, and each of the original code's bugs as a regression."""

import sys
import types

import numpy as np
import pytest

pytest.importorskip("sklearn")

from sifti import projection  # noqa: E402
from sifti.projection import cluster, reduce  # noqa: E402


def groups(*sizes, dims=20, spread=0.05, seed=0):
    """Tight groups of vectors around far-apart centers, largest last (so
    renumbering by size has work to do)."""
    rng = np.random.default_rng(seed)
    centers = rng.normal(size=(len(sizes), dims)) * 10
    rows = [
        center + rng.normal(scale=spread, size=(size, dims))
        for center, size in zip(centers, sizes, strict=True)
    ]
    return np.vstack(rows)


def test_known_groups_are_found_and_numbered_by_size():
    vectors = groups(5, 12, 8)
    # eom: three obvious groups (leaf prefers the finest clusters, by design).
    clustering = cluster(vectors, reduce_to=None, selection="eom", outlier_passes=0)
    assert clustering.count == 3 and clustering.noise == 0
    assert clustering.sizes == {0: 12, 1: 8, 2: 5}  # largest first
    assert set(clustering.labels[5:17]) == {0}  # the 12-vector group is 0
    assert list(clustering.size_of_each()[:5]) == [5] * 5
    assert clustering.info["clusters"] == 3 and clustering.info["seed"] == 42


def test_runs_repeat_exactly():
    vectors = groups(6, 9, 7)
    first = cluster(vectors, reduce_to=5, reduce_with="pca", epsilon=0)
    second = cluster(vectors, reduce_to=5, reduce_with="pca", epsilon=0)
    assert np.array_equal(first.labels, second.labels)
    assert first.info["reduction"]["method"] == "pca"


def test_progress_stages_move_forward():
    seen = []
    cluster(
        groups(6, 9),
        reduce_to=4,
        reduce_with="pca",
        epsilon=0,
        max_cluster_size=5,
        progress=lambda stage, fraction: seen.append((stage, fraction)),
    )
    messages = [message for message, _ in seen]
    # Capitalized, with their numbers: they're shown in progress logs.
    assert messages[0] == "Reducing 15 vectors from 20 to 4 dimensions (PCA)"
    assert messages[1] == "Clustering 15 points (HDBSCAN, leaf)"
    assert any(message.startswith("Splitting ") for message in messages)
    assert messages[-1].startswith("Found ") and "unclustered" in messages[-1]
    fractions = [fraction for _, fraction in seen]
    assert fractions == sorted(fractions)


def test_too_few_vectors_are_all_noise_without_failing():
    clustering = cluster(groups(2), reduce_to=None)
    assert clustering.count == 0 and clustering.noise == 2
    with pytest.raises(ValueError, match="at least 2"):
        cluster(np.zeros((1, 3)))


# ------------------------------------------- the original's bugs, pinned down


def test_outliers_still_noise_stay_noise():
    """Was: the outlier pass's noise (-1) plus the cluster count became the
    last real cluster's label, silently merging into it."""
    labels = np.array([0, 0, 0, 1, 1, 1, -1, -1, -1, -1, -1])
    original = projection._hdbscan
    try:
        # The outliers' own clustering: four together, one still noise.
        projection._hdbscan = lambda points, **options: np.array([0, 0, 0, 0, -1])
        updated, found = projection._cluster_outliers(
            np.zeros((11, 2)),
            labels,
            min_cluster_size=3,
            min_samples=1,
            epsilon=0.0,
            selection="leaf",
            backend="scikit-learn",
        )
    finally:
        projection._hdbscan = original
    assert found == 1
    assert list(updated[6:10]) == [2, 2, 2, 2]  # a new cluster, after 0 and 1
    assert updated[10] == -1  # still noise: not merged into cluster 1


def test_new_clusters_never_reuse_a_label():
    """Was: splits numbered past the largest label, outlier passes past the
    cluster count, so after a split they could collide."""
    labels = np.array([0, 0, 0, 0, 5, 5, -1, -1, -1, -1])  # labels with a gap
    points = np.vstack(
        [[[0.0, 0.0], [0.1, 0.0], [5.0, 5.0], [5.1, 5.0]], np.ones((6, 2))],
    )
    split, count = projection._split_oversized(points, labels, 3, seed=0)
    assert count == 1 and set(split[:4]) <= {6, 7}  # past 5, not past the count
    original = projection._hdbscan
    try:
        projection._hdbscan = lambda points, **options: np.zeros(
            len(points),
            dtype=int,
        )
        updated, _ = projection._cluster_outliers(
            points,
            split,
            min_cluster_size=3,
            min_samples=1,
            epsilon=0.0,
            selection="leaf",
            backend="scikit-learn",
        )
    finally:
        projection._hdbscan = original
    assert set(updated[6:]) == {int(split.max()) + 1}  # past every label so far


def test_clusters_just_over_the_limit_are_split():
    """Was: round(size / max) gave 1 part for sizes up to 1.5 times the
    limit, so those clusters stayed whole."""
    points = np.vstack([np.zeros((2, 2)), np.full((2, 2), 9.0)])
    labels = np.array([0, 0, 0, 0])  # 4 vectors, limit 3: needs 2 parts
    split, count = projection._split_oversized(points, labels, 3, seed=0)
    assert count == 1 and len(set(split)) == 2


def test_renumbering_is_contiguous_and_keeps_noise():
    renumbered, sizes = projection._by_size(np.array([7, 7, 3, -1, 3, 3, 9]))
    assert list(renumbered) == [1, 1, 0, -1, 0, 0, 2]
    assert sizes == {0: 3, 1: 2, 2: 1}


# ------------------------------------------------------------------ reduce


def test_pca_reduces_deterministically():
    vectors = groups(5, 5, dims=8)
    first = reduce(vectors, 2, method="pca")
    assert first.coordinates.shape == (10, 2)
    again = reduce(vectors, 2, method="pca")
    assert np.allclose(first.coordinates, again.coordinates)
    assert first.info["method"] == "pca" and first.info["metric"] == "cosine"
    with pytest.raises(ValueError, match="needs method='umap'"):
        reduce(vectors, 2, method="pca", target=[0] * 10)
    with pytest.raises(ValueError, match="at least 1"):
        reduce(vectors, 0)


def test_umap_gets_the_settings_and_the_labels():
    received = {}

    class UMAP:
        def __init__(self, **options):
            received.update(options)

        def fit_transform(self, matrix, y=None):
            received["y"] = y
            return np.zeros((len(matrix), received["n_components"]))

    sys.modules["umap"] = types.SimpleNamespace(UMAP=UMAP)
    try:
        vectors = groups(4, 4, dims=6)
        labels = [0, 0, 0, 0, 1, 1, 1, -1]
        result = reduce(vectors, 3, target=labels, source={"model": "m"})
    finally:
        del sys.modules["umap"]
    assert result.coordinates.shape == (8, 3)
    assert received["n_neighbors"] == 7  # capped below the vector count
    assert (received["metric"], received["min_dist"]) == ("cosine", 0.05)
    assert received["random_state"] == 42  # repeatable by default
    assert list(received["y"]) == labels  # clusters laid out apart
    assert result.info["supervised"] and result.info["source"] == {"model": "m"}
    with pytest.raises(ValueError, match="8 vectors but 2 target labels"):
        reduce(vectors, 2, target=[0, 1])
    assert "compatibility_layout" not in received  # an older UMAP: not named


def test_a_umap_offering_the_new_layout_is_asked_for_the_old_one():
    """UMAP 0.6 warns that its default layout will change unless
    compatibility_layout is set: sifti keeps the 0.5 layout (the same
    layouts, the same for a seed), which also quiets the warning."""
    made = {}

    class UMAP:
        def __init__(
            self,
            n_neighbors=15,
            min_dist=0.1,
            metric="euclidean",
            n_components=2,
            random_state=None,
            target_weight=0.5,
            compatibility_layout=None,
        ):
            made.update(compatibility_layout=compatibility_layout, n=n_components)

        def fit_transform(self, matrix, y=None):
            return np.zeros((len(matrix), made["n"]))

    sys.modules["umap"] = types.SimpleNamespace(UMAP=UMAP)
    try:
        reduce(groups(4, 4, dims=6), 2)
    finally:
        del sys.modules["umap"]
    assert made["compatibility_layout"] is True


# --------------------------------------------------- the two HDBSCAN libraries


def test_the_hdbscan_package_is_preferred_and_gets_settings_as_given():
    received = {}

    class HDBSCAN:
        def __init__(self, **options):
            received.update(options)

        def fit_predict(self, points):
            return np.zeros(len(points), dtype=int)

    sys.modules["hdbscan"] = types.SimpleNamespace(HDBSCAN=HDBSCAN)
    try:
        clustering = cluster(groups(4, 4), reduce_to=None, min_samples=1)
    finally:
        del sys.modules["hdbscan"]
    assert received["min_samples"] == 1  # as given: its own counting
    assert received["cluster_selection_method"] == "leaf"
    assert clustering.info["backend"] == "hdbscan"


def test_scikit_learn_gets_min_samples_as_it_counts_them():
    from sklearn import cluster as sklearn_cluster

    received = {}
    original = sklearn_cluster.HDBSCAN

    class Recording(original):
        def __init__(self, copy=False, **options):  # copy: as the real one has
            received.update(options)
            super().__init__(copy=copy, **options)

    sklearn_cluster.HDBSCAN = Recording
    try:
        clustering = cluster(
            groups(5, 6),
            reduce_to=None,
            min_samples=1,
            epsilon=0,
            backend="scikit-learn",  # wherever hdbscan is installed, too
        )
    finally:
        sklearn_cluster.HDBSCAN = original
    assert received["min_samples"] == 2  # the point itself counts there
    assert clustering.info["backend"] == "scikit-learn"


def test_scikit_learns_epsilon_failure_is_explained():
    from sklearn import cluster as sklearn_cluster

    class Failing:
        def __init__(self, **options):
            pass

        def fit_predict(self, points):
            raise TypeError("only 0-dimensional arrays can be converted")

    original = sklearn_cluster.HDBSCAN
    sklearn_cluster.HDBSCAN = Failing
    try:
        with pytest.raises(RuntimeError, match="install the hdbscan package"):
            cluster(
                groups(5, 6),
                reduce_to=None,
                epsilon=0.15,
                backend="scikit-learn",
            )
    finally:
        sklearn_cluster.HDBSCAN = original


def test_a_named_backend_is_used_or_its_absence_reported():
    from sifti.projection import hdbscan_backend

    assert hdbscan_backend("scikit-learn") == "scikit-learn"
    hidden = sys.modules.get("hdbscan", "absent")
    sys.modules["hdbscan"] = None  # as if not installed
    try:
        assert hdbscan_backend("auto") == "scikit-learn"  # falls back
        with pytest.raises(ImportError, match="needs the hdbscan package"):
            hdbscan_backend("hdbscan")  # named: no silent fallback
    finally:
        if hidden == "absent":
            del sys.modules["hdbscan"]
        else:
            sys.modules["hdbscan"] = hidden
