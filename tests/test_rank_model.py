from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "Src"))

from bot_perception import load_dataset, load_rank_model_artifact, quick_train_model


def test_training_uses_platform_independent_paths(tmp_path):
    for label, value in ((0, 0), (0, 10), (1, 240), (1, 255)):
        image = np.full((4, 4), value, dtype=np.uint8)
        index = len(list(tmp_path.glob("*.png")))
        cv2.imwrite(str(tmp_path / f"{label}_input_{index}.png"), image)

    x_train, y_train = load_dataset(tmp_path)
    assert x_train.shape == (4, 16)
    assert sorted(set(y_train.tolist())) == [0, 1]

    model_path = tmp_path / "rank_model.npz"
    sklearn_model = quick_train_model(tmp_path, model_path=model_path, save=True)
    frozen_model = load_rank_model_artifact(model_path)

    assert frozen_model.classes_.tolist() == [0, 1]
    np.testing.assert_allclose(
        frozen_model.predict_proba(x_train),
        sklearn_model.predict_proba(x_train),
        rtol=1e-12,
        atol=1e-12,
    )


def test_legacy_multiclass_pickle_migrates_without_changing_probabilities(tmp_path):
    import pickle

    from sklearn.linear_model import LogisticRegression

    from bot_perception import migrate_legacy_rank_model

    rng = np.random.default_rng(42)
    x_train = np.vstack(
        [rng.normal(loc=label * 3.0, scale=0.4, size=(8, 6)) for label in range(3)]
    )
    y_train = np.repeat(np.arange(3), 8)
    sklearn_model = LogisticRegression(max_iter=1000, random_state=42).fit(
        x_train, y_train
    )

    legacy_path = tmp_path / "rank_model.pkl"
    stable_path = tmp_path / "rank_model.npz"
    with legacy_path.open("wb") as model_file:
        pickle.dump(sklearn_model, model_file)

    migrated_model = migrate_legacy_rank_model(legacy_path, stable_path)

    assert stable_path.exists()
    np.testing.assert_allclose(
        migrated_model.predict_proba(x_train),
        sklearn_model.predict_proba(x_train),
        rtol=1e-12,
        atol=1e-12,
    )


def test_invalid_artifact_retrains_from_explicit_dataset(tmp_path):
    import pytest
    from bot_perception import load_rank_model

    stable = tmp_path / "model.npz"
    stable.write_bytes(b"broken artifact")
    dataset = tmp_path / "training"
    dataset.mkdir()
    for label, value in ((0, 0), (0, 10), (1, 240), (1, 255)):
        assert cv2.imwrite(str(dataset / f"{label}_input_{value}.png"), np.full((4, 4), value, np.uint8))

    with pytest.warns(RuntimeWarning, match="Ignoring invalid rank model"):
        loaded = load_rank_model(stable, tmp_path / "missing.pkl", dataset)
    assert load_rank_model_artifact(stable).n_features_in_ == 16
    assert loaded.predict_proba(np.full(16, 255))[0, 1] > 0.9


def test_missing_or_unusable_model_explains_recovery(tmp_path):
    import pytest
    from bot_perception import load_rank_model

    legacy = tmp_path / "invalid.pkl"
    legacy.write_bytes(b"broken pickle")
    with pytest.raises(RuntimeError, match="no training PNG files"):
        load_rank_model(tmp_path / "missing.npz", legacy, tmp_path / "unknown")


def test_rank_color_and_prediction_errors(monkeypatch, tmp_path):
    import pytest
    import bot_perception as vision

    with pytest.raises(FileNotFoundError, match="Could not read"):
        vision.get_color(tmp_path / "missing.png")
    with pytest.raises(FileNotFoundError, match="Could not read"):
        vision.match_rank(tmp_path / "missing.png")
    img = tmp_path / "tile.png"
    assert cv2.imwrite(str(img), np.zeros((120, 120, 3), np.uint8))
    np.testing.assert_array_equal(vision.get_color(img, crop=True), np.zeros((5, 3)))
    model = vision.FrozenRankModel(np.array([1, 2, 3]), np.zeros((3, 14400)), np.array([4., 0., 0.]), "ovr")
    monkeypatch.setattr(vision, "load_rank_model", lambda: model)
    assert vision.match_rank(img) == (1, 0.495)
    with pytest.raises(ValueError, match="Expected 14400"):
        model.predict_proba(np.ones(3))


def test_load_dataset_skips_unreadable_files_and_rejects_mixed_sizes(tmp_path):
    import pytest
    from bot_perception import load_dataset

    (tmp_path / "broken.png").write_bytes(b"not an image")
    with pytest.raises(FileNotFoundError, match="No training PNG"):
        load_dataset(tmp_path)
    assert cv2.imwrite(str(tmp_path / "1_input_1.png"), np.zeros((3, 3), np.uint8))
    assert cv2.imwrite(str(tmp_path / "2_input_2.png"), np.zeros((4, 3), np.uint8))
    with pytest.raises(ValueError, match="inconsistent dimensions"):
        load_dataset(tmp_path)


def test_rank_model_version_and_mode_rejected(tmp_path):
    import pytest
    from bot_perception import load_rank_model_artifact

    stable = tmp_path / "test.npz"
    for version, mode, error in ((9, "ovr", "format version"), (1, "other", "inference mode")):
        np.savez(stable, format_version=version, mode=mode, classes=np.array([0, 1]),
                 coef=np.zeros((1, 4)), intercept=np.zeros(1))
        with pytest.raises(ValueError, match=error):
            load_rank_model_artifact(stable)
