#!/usr/bin/env python3
"""Download Qwen2.5-Coder 3B into this folder and make it the Ollama model the assistant falls back to.

    python ml/raw_model/setup_ollama.py            # download if needed, check, create the Ollama model, test it
    python ml/raw_model/setup_ollama.py --check    # only test that Ollama has the model and answers

Needs Ollama (https://ollama.com/download), running. The file is about 2.1 GB and is checked against its SHA-256; a
correct file that is already here is not downloaded again, and a broken download carries on where it stopped.
Ollama copies the file into its own store, so the model takes about 4.2 GB of disk while both copies exist.
OLLAMA_HOST, if set, names the Ollama server (default http://127.0.0.1:11434). Standard library only.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILE = "qwen2.5-coder-3b-instruct-q4_k_m.gguf"
SHA256 = "724fb256bec1ff062b2f65e4569e871ad2e95ab2a3989723d1769c54294730b7"
SIZE = 2_104_932_800
# Pinned to one revision of Qwen's repository, so everyone gets the file this checksum names.
URL = (
    "https://huggingface.co/Qwen/Qwen2.5-Coder-3B-Instruct-GGUF/resolve/"
    f"f74adce6aa16316c625447af059dbebe4983757c/{FILE}"
)
MODEL_NAME = "terralink-qwen"  # the server's OLLAMA_MODEL


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(target):
    partial = target.with_name(target.name + ".part")
    have = partial.stat().st_size if partial.exists() else 0
    request = urllib.request.Request(URL, headers={"Range": f"bytes={have}-"} if have else {})
    with urllib.request.urlopen(request, timeout=60) as response, partial.open("ab" if have else "wb") as out:
        if have and response.status != 206:  # the server ignored the range: start again
            out.truncate(0)
            have = 0
        shown = -1
        while block := response.read(1 << 20):
            out.write(block)
            have += len(block)
            percent = have * 100 // SIZE
            if percent // 5 != shown:
                shown = percent // 5
                print(f"  {percent:3d}%  {have / 1e9:.2f} of {SIZE / 1e9:.2f} GB", flush=True)
    partial.replace(target)


def ensure_file():
    target = HERE / FILE
    if target.is_file() and target.stat().st_size == SIZE and sha256(target) == SHA256:
        print(f"Model file already here and correct: {target.name}")
        return
    if target.is_file():
        print(f"{target.name} is not the expected file: downloading it again.")
        target.unlink()
    print(f"Downloading {FILE} (2.1 GB) from Hugging Face ...")
    download(target)
    if sha256(target) != SHA256:
        target.unlink()
        sys.exit("The downloaded file does not match its checksum, so it was removed. Run this again.")
    print("Downloaded and checked.")


def ollama_command():
    found = shutil.which("ollama")
    if found:
        return found
    windows = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    if windows.is_file():
        return str(windows)
    sys.exit("Ollama is not installed. Get it from https://ollama.com/download, start it, then run this again.")


def ollama_url():
    host = os.environ.get("OLLAMA_HOST", "").strip() or "127.0.0.1:11434"
    if host.startswith("0.0.0.0"):
        host = "127.0.0.1" + host[len("0.0.0.0") :]
    return host if host.startswith("http") else f"http://{host}"


def create_model():
    print(f"Creating the Ollama model {MODEL_NAME} ...")
    result = subprocess.run([ollama_command(), "create", MODEL_NAME, "-f", "Modelfile"], cwd=HERE)
    if result.returncode != 0:
        sys.exit("ollama create failed. Is Ollama running? Start it, then run this again.")


def test_model():
    body = {
        "model": MODEL_NAME,
        "messages": [{"role": "user", "content": 'Reply with the JSON object {"ok": true} and nothing else.'}],
        "format": "json",
        "stream": False,
    }
    request = urllib.request.Request(
        f"{ollama_url()}/api/chat", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            reply = json.load(response)["message"]["content"]
    except OSError as error:
        sys.exit(f"Ollama did not answer at {ollama_url()} ({error}). Start Ollama, then run this with --check.")
    print(f"{MODEL_NAME} answered in {time.monotonic() - started:.0f} s: {reply.strip()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only test that Ollama has the model and answers")
    args = parser.parse_args()
    if not args.check:
        ensure_file()
        create_model()
    test_model()
    print("Ready. In server/.env set OLLAMA_URL (see ml/raw_model/README.md) and restart the API.")


if __name__ == "__main__":
    main()
