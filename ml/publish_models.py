#!/usr/bin/env python3
"""Publish the model weights listed in ml/models.json to a private, versioned Hugging Face repo.

    python3 ml/publish_models.py --models-from <checkout that holds the weights> --dry-run
    python3 ml/publish_models.py --models-from <checkout that holds the weights> --env-file <.env>

The weights are git-ignored, so --models-from names the checkout they were downloaded into.
The token comes from HF_TOKEN (environment, or --env-file) and needs write access.
Each version becomes a git tag. An existing tag is never overwritten: raise "version" in models.json.
Needs: pip install huggingface_hub
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

MANIFEST = Path(__file__).with_name("models.json")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def stage(manifest, source_root, target):
    """Checks every file against its checksum, then lays out the repo contents under target."""
    problems = []
    for folder, model in manifest["models"].items():
        for name, spec in model["files"].items():
            source = source_root / spec["source"]
            if not source.is_file():
                problems.append(f"missing: {source}")
            elif sha256(source) != spec["sha256"]:
                problems.append(f"checksum differs: {source}")
            else:
                print(f"ok  {folder}/{name}  {source.stat().st_size / 1e6:.1f} MB")
                if target:
                    (target / folder).mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, target / folder / name)
    if problems:
        sys.exit("\n".join(problems))
    if target:
        shutil.copy2(MANIFEST, target / "manifest.json")
        (target / "README.md").write_text(model_card(manifest), encoding="utf-8")


def model_card(manifest):
    lines = ["# TerraLink models", "", f"Version {manifest['version']}. Private: used by the TerraLink backend."]
    for folder, model in manifest["models"].items():
        lines += ["", f"## {folder}", ""]
        lines += [f"- **{key}:** {value}" for key, value in model.items() if key != "files"]
    return "\n".join(lines) + "\n"


def token_from(env_file):
    for line in Path(env_file).read_text(encoding="utf-8").splitlines():
        if line.startswith("HF_TOKEN="):
            return line.split("=", 1)[1].strip().strip("\"'")
    sys.exit(f"No HF_TOKEN= line in {env_file}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models-from", required=True, type=Path, help="checkout that holds the weights")
    parser.add_argument("--repo", help="owner/name (default: <your account>/terralink-models)")
    parser.add_argument("--env-file", help="file with an HF_TOKEN= line")
    parser.add_argument("--dry-run", action="store_true", help="check the files only; upload nothing")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if args.dry_run:
        stage(manifest, args.models_from, None)
        print(f"Dry run: all files match {manifest['version']}. Nothing was uploaded.")
        return

    from huggingface_hub import HfApi

    api = HfApi(token=token_from(args.env_file) if args.env_file else os.environ.get("HF_TOKEN"))
    repo = args.repo or f"{api.whoami()['name']}/terralink-models"
    api.create_repo(repo, private=True, exist_ok=True, repo_type="model")
    if not api.repo_info(repo).private:
        sys.exit(f"{repo} is public. Make it private first, or choose another --repo.")
    version = manifest["version"]
    if any(tag.name == version for tag in api.list_repo_refs(repo).tags):
        sys.exit(f"{repo} already has {version}. Raise \"version\" in models.json to publish new weights.")

    with tempfile.TemporaryDirectory() as folder:
        stage(manifest, args.models_from, Path(folder))
        api.upload_folder(repo_id=repo, folder_path=folder, commit_message=f"TerraLink models {version}")
    api.create_tag(repo, tag=version)
    print(f"Published {repo}@{version}")


if __name__ == "__main__":
    main()
