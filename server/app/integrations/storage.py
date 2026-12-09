"""Where uploaded files are kept. Services talk to the `Storage` protocol, so the folder on disk can later be swapped
for Supabase Storage without touching them. A file is addressed by (bucket, path), as in the `media` table."""

import asyncio
import os
from pathlib import Path
from typing import Protocol


class Storage(Protocol):
    async def put(self, bucket: str, path: str, data: bytes) -> None: ...

    async def get(self, bucket: str, path: str) -> bytes | None:
        """The file's bytes, or None when there is no such file."""

    async def remove(self, bucket: str, paths: list[str]) -> list[str]:
        """Deletes the files and returns the paths that are gone (a file that was already missing counts as gone)."""


class DiskStorage:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    def _locate(self, bucket: str, path: str) -> Path:
        located = (self.root / bucket / path).resolve()
        # A path that climbs out of the bucket folder ("../x") never reaches the disk.
        if not located.is_relative_to((self.root / bucket).resolve()) or located == self.root / bucket:
            raise ValueError(f"Not a valid storage path: {bucket}/{path}")
        return located

    async def put(self, bucket: str, path: str, data: bytes) -> None:
        await asyncio.to_thread(self._put, self._locate(bucket, path), data)

    @staticmethod
    def _put(target: Path, data: bytes) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        # Written beside the file and moved into place, so nobody ever reads half a photo.
        scratch = target.with_name(target.name + ".part")
        scratch.write_bytes(data)
        os.replace(scratch, target)

    async def get(self, bucket: str, path: str) -> bytes | None:
        target = self._locate(bucket, path)
        try:
            return await asyncio.to_thread(target.read_bytes)
        except FileNotFoundError:
            return None

    async def remove(self, bucket: str, paths: list[str]) -> list[str]:
        gone = []
        for path in paths:
            await asyncio.to_thread(self._locate(bucket, path).unlink, True)
            gone.append(path)
        return gone
