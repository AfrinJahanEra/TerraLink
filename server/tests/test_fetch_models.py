import hashlib
import shutil

import pytest

import fetch_models


def make_manifest(tmp_path):
    """A manifest over three tiny files: two .onnx, one checkpoint."""
    source = tmp_path / "checkout"
    files = {
        "demo/a": {"a.onnx": b"first model", "a.pth": b"first checkpoint"},
        "demo/b": {"b.onnx": b"second model"},
    }
    models = {}
    for folder, entries in files.items():
        spec_files = {}
        for name, data in entries.items():
            path = source / "weights" / folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            spec_files[name] = {
                "source": f"weights/{folder}/{name}",
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        models[folder] = {"files": spec_files}
    return {"version": "vtest", "models": models}, source


def test_fetches_only_the_onnx_files_by_default(tmp_path):
    manifest, source = make_manifest(tmp_path)
    dest = tmp_path / "out"
    fetched, kept, problems = fetch_models.fetch(manifest, dest, fetch_models.from_local(source))
    assert sorted(fetched) == ["demo/a/a.onnx", "demo/b/b.onnx"]
    assert kept == [] and problems == []
    assert not (dest / "demo/a/a.pth").exists()


def test_all_adds_the_checkpoints(tmp_path):
    manifest, source = make_manifest(tmp_path)
    fetched, _, _ = fetch_models.fetch(
        manifest, tmp_path / "out", fetch_models.from_local(source), include_checkpoints=True
    )
    assert "demo/a/a.pth" in fetched


def test_second_run_keeps_files_that_are_already_right(tmp_path):
    manifest, source = make_manifest(tmp_path)
    dest = tmp_path / "out"
    fetch_models.fetch(manifest, dest, fetch_models.from_local(source))
    calls = []

    def provide(folder, name, spec, target):
        calls.append(name)

    fetched, kept, problems = fetch_models.fetch(manifest, dest, provide)
    assert calls == [] and fetched == [] and problems == []
    assert sorted(kept) == ["demo/a/a.onnx", "demo/b/b.onnx"]


def test_a_corrupted_file_is_replaced(tmp_path):
    manifest, source = make_manifest(tmp_path)
    dest = tmp_path / "out"
    fetch_models.fetch(manifest, dest, fetch_models.from_local(source))
    (dest / "demo/a/a.onnx").write_bytes(b"damaged")
    fetched, kept, problems = fetch_models.fetch(manifest, dest, fetch_models.from_local(source))
    assert fetched == ["demo/a/a.onnx"] and kept == ["demo/b/b.onnx"] and problems == []
    assert (dest / "demo/a/a.onnx").read_bytes() == b"first model"


def test_a_source_with_the_wrong_content_is_rejected_and_removed(tmp_path):
    manifest, source = make_manifest(tmp_path)
    (source / "weights/demo/b/b.onnx").write_bytes(b"not the published weights")
    dest = tmp_path / "out"
    fetched, _, problems = fetch_models.fetch(manifest, dest, fetch_models.from_local(source))
    assert fetched == ["demo/a/a.onnx"]
    assert len(problems) == 1 and "demo/b/b.onnx" in problems[0] and "checksum" in problems[0]
    assert not (dest / "demo/b/b.onnx").exists()


def test_a_missing_source_is_reported(tmp_path):
    manifest, source = make_manifest(tmp_path)
    shutil.rmtree(source / "weights/demo/a")
    _, _, problems = fetch_models.fetch(manifest, tmp_path / "out", fetch_models.from_local(source))
    assert len(problems) == 1 and "not found" in problems[0]


def test_a_flat_models_folder_works_and_extra_models_are_ignored(tmp_path):
    manifest, source = make_manifest(tmp_path)
    flat = tmp_path / "models"
    for folder, model in manifest["models"].items():
        for name, spec in model["files"].items():
            target = flat / folder.split("/")[-1] / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / spec["source"], target)
    (flat / "yolo_extra").mkdir()
    (flat / "yolo_extra" / "model.onnx").write_bytes(b"not in the manifest")
    dest = tmp_path / "out"
    fetched, _, problems = fetch_models.fetch(manifest, dest, fetch_models.from_folder(flat))
    assert sorted(fetched) == ["demo/a/a.onnx", "demo/b/b.onnx"] and problems == []
    assert not (dest / "yolo_extra").exists()


def test_a_flat_folder_with_a_model_missing_is_reported(tmp_path):
    manifest, _ = make_manifest(tmp_path)
    (tmp_path / "empty").mkdir()
    _, _, problems = fetch_models.fetch(manifest, tmp_path / "out", fetch_models.from_folder(tmp_path / "empty"))
    assert len(problems) == 2 and all("not found" in line for line in problems)


def test_only_limits_the_folders(tmp_path):
    manifest, source = make_manifest(tmp_path)
    fetched, _, _ = fetch_models.fetch(
        manifest, tmp_path / "out", fetch_models.from_local(source), only=["demo/b"]
    )
    assert fetched == ["demo/b/b.onnx"]


def test_check_reports_missing_and_wrong_files(tmp_path):
    manifest, source = make_manifest(tmp_path)
    dest = tmp_path / "out"
    assert sorted(fetch_models.check(manifest, dest)) == ["missing: demo/a/a.onnx", "missing: demo/b/b.onnx"]
    fetch_models.fetch(manifest, dest, fetch_models.from_local(source))
    assert fetch_models.check(manifest, dest) == []
    (dest / "demo/b/b.onnx").write_bytes(b"x")
    assert fetch_models.check(manifest, dest) == ["checksum differs: demo/b/b.onnx"]


def test_the_real_manifest_lists_the_three_runtime_models():
    import json

    manifest = json.loads(fetch_models.MANIFEST.read_text(encoding="utf-8"))
    names = [f"{folder}/{name}" for folder, name, _ in fetch_models.wanted(manifest)]
    assert names == [
        "satellite-waste/segformer_b0/segformer_b0.onnx",
        "satellite-waste/unet_r34/unet_r34.onnx",
        "waste-detection/rfdetr_nano/model.onnx",
    ]
