#!/usr/bin/env python3
"""Put the model weights listed in ml/models.json where the backend reads them, and check every checksum.

    python3 ml/fetch_models.py --from-folder <a models folder: <model>/<file>>
    python3 ml/fetch_models.py --from-local <checkout that holds the weights>
    python3 ml/fetch_models.py --from-hf <owner/name> [--env-file <.env>]
    python3 ml/fetch_models.py --check

--from-folder is for a plain folder of downloaded models laid out as <model>/<file>, for example models/segformer_b0/segformer_b0.onnx;
extra models in it are ignored. Files go to MODEL_DIR (default server/models, which git ignores) in the same layout as the Hugging Face repo:
<model folder>/<file>. A file that is already there with the right checksum is left alone, so running this twice
is cheap. By default only the .onnx files the server runs are fetched; --all adds the training checkpoints.
--from-hf downloads the revision named by "version" in models.json, so the server always gets the weights it was
tested with. Needs: pip install huggingface_hub (--from-hf only).
"""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from publish_models import MANIFEST, sha256, token_from

DEFAULT_DEST = Path(__file__).resolve().parent.parent / "server" / "models"


def wanted(manifest, only=None, include_checkpoints=False):
    """The (folder, file name, spec) triples to fetch, in manifest order."""
    for folder, model in manifest["models"].items():
        if only and folder not in only:
            continue
        for name, spec in model["files"].items():
            if include_checkpoints or name.endswith(".onnx"):
                yield folder, name, spec


def is_current(path, spec):
    return path.is_file() and sha256(path) == spec["sha256"]


def fetch(manifest, dest, provide, only=None, include_checkpoints=False):
    """Makes every wanted file exist in dest with the manifest checksum.

    provide(folder, name, spec, target) must write the file to target. Returns (fetched, kept, problems)."""
    fetched, kept, problems = [], [], []
    for folder, name, spec in wanted(manifest, only, include_checkpoints):
        target = dest / folder / name
        label = f"{folder}/{name}"
        if is_current(target, spec):
            kept.append(label)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            provide(folder, name, spec, target)
        except (OSError, ImportError, ValueError, KeyError) as error:
            problems.append(f"{label}: {error}")
            continue
        if is_current(target, spec):
            fetched.append(label)
        else:
            target.unlink(missing_ok=True)
            problems.append(f"{label}: checksum differs from models.json, file removed")
    return fetched, kept, problems


def check(manifest, dest, only=None, include_checkpoints=False):
    """Returns a list of problems; empty means everything wanted is present and correct."""
    problems = []
    for folder, name, spec in wanted(manifest, only, include_checkpoints):
        path = dest / folder / name
        if not path.is_file():
            problems.append(f"missing: {folder}/{name}")
        elif sha256(path) != spec["sha256"]:
            problems.append(f"checksum differs: {folder}/{name}")
    return problems


def from_local(root):
    def provide(folder, name, spec, target):
        source = root / spec["source"]
        if not source.is_file():
            raise OSError(f"not found: {source}")
        shutil.copy2(source, target)

    return provide


def from_folder(root):
    """A flat folder of downloaded models: <root>/<last part of the model folder>/<file>."""

    def provide(folder, name, spec, target):
        source = root / Path(folder).name / name
        if not source.is_file():
            raise OSError(f"not found: {source}")
        shutil.copy2(source, target)

    return provide


def from_hf(repo, version, token):
    from huggingface_hub import hf_hub_download

    def provide(folder, name, spec, target):
        cached = hf_hub_download(repo_id=repo, filename=f"{folder}/{name}", revision=version, token=token)
        shutil.copy2(cached, target)

    return provide


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--from-folder", type=Path, metavar="FOLDER", help="copy from a plain folder laid out as <model>/<file>")
    source.add_argument("--from-local", type=Path, metavar="CHECKOUT", help="copy from a checkout that holds the weights")
    source.add_argument("--from-hf", metavar="OWNER/NAME", help="download from the private Hugging Face repo")
    source.add_argument("--check", action="store_true", help="only verify what is already in the destination")
    parser.add_argument("--dest", type=Path, help="default: $MODEL_DIR, else server/models")
    parser.add_argument("--only", action="append", metavar="FOLDER", help="a model folder from models.json; repeatable")
    parser.add_argument("--all", action="store_true", help="include the training checkpoints (.pt, .pth)")
    parser.add_argument("--env-file", help="file with an HF_TOKEN= line (else the HF_TOKEN environment variable)")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    dest = args.dest or Path(os.environ.get("MODEL_DIR") or DEFAULT_DEST)
    if args.only:
        unknown = [name for name in args.only if name not in manifest["models"]]
        if unknown:
            sys.exit(f"Not in models.json: {', '.join(unknown)}. Choose from: {', '.join(manifest['models'])}")

    if args.check:
        problems = check(manifest, dest, args.only, args.all)
        if problems:
            sys.exit("\n".join(problems + [f"Not ready. Fetch with --from-folder, --from-local or --from-hf (destination {dest})."]))
        print(f"All wanted files in {dest} match {manifest['version']}.")
        return

    if args.from_folder:
        provide = from_folder(args.from_folder)
    elif args.from_local:
        provide = from_local(args.from_local)
    else:
        token = token_from(args.env_file) if args.env_file else os.environ.get("HF_TOKEN")
        provide = from_hf(args.from_hf, manifest["version"], token)

    fetched, kept, problems = fetch(manifest, dest, provide, args.only, args.all)
    for label in fetched:
        print(f"fetched  {label}")
    for label in kept:
        print(f"kept     {label}  (already correct)")
    if problems:
        sys.exit("\n".join(problems))
    print(f"Done: {len(fetched)} fetched, {len(kept)} already there. Version {manifest['version']} in {dest}")


if __name__ == "__main__":
    main()
