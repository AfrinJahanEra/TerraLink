"""Photo uploads and who may read them back (BACKEND_PLAN.md §3, §4a).

A resident's photo is scanned the moment it is uploaded, before the report exists: the form shows the result at once, and
the report only goes through when a stored photo shows waste. Staff photos (proof of work, receipts, a lake's baseline) are
stored without a scan. Every photo starts "unattached"; it becomes attached when a report, proof or expense uses it, and
the daily job removes the ones nobody used."""

import asyncio
import hashlib
import logging
from uuid import UUID, uuid4

import asyncpg

from app.core.errors import Forbidden, NotFound
from app.integrations.openrouter_vision import WasteVisionVerifier
from app.integrations.storage import Storage
from app.ml.waste_detector import DetectorUnavailable, Scan, WasteDetector
from app.repositories.media import MediaRepository
from app.schemas.media import MediaOut, ScanOut
from app.schemas.team import Member
from app.services.images import prepare

log = logging.getLogger("terralink.media")

BUCKET = "media"
STAFF_KINDS = ("completion", "receipt", "baseline", "report")


class MediaService:
    def __init__(
        self,
        pool: asyncpg.Pool,
        storage: Storage,
        detector: WasteDetector | None,
        vision_verifier: WasteVisionVerifier | None = None,
    ):
        self.pool = pool
        self.storage = storage
        self.detector = detector
        self.vision_verifier = vision_verifier

    async def _store(self, repo: MediaRepository, kind: str, data: bytes, *, width: int, height: int, by: UUID | None,
                     position: tuple[float | None, float | None] = (None, None)) -> UUID:  # fmt: skip
        """Writes the file, then its row. The caller removes the file if a later step fails."""
        media_id = uuid4()
        path = f"{kind}/{media_id}.jpg"
        await self.storage.put(BUCKET, path, data)
        await repo.insert(
            media_id, bucket=BUCKET, path=path, kind=kind, mime="image/jpeg", size=len(data),
            sha256=hashlib.sha256(data).hexdigest(), width=width, height=height, exif_lat=position[0],
            exif_lon=position[1], uploaded_by=by,
        )  # fmt: skip
        return media_id

    async def scan_report_photo(self, raw: bytes, by: Member | None = None) -> ScanOut:
        """Stores the photo for a report, runs the waste check, and stores the marked-up copy when waste was found."""
        if self.detector is None:
            raise DetectorUnavailable(
                "The photo check is not set up on this server. Ask TerraLink staff to enter your report.",
                code="detector_missing",
            )
        prepared = prepare(raw)
        scan = await asyncio.to_thread(self.detector.detect, prepared.image)
        if not scan.result.get("hasWaste") and self.vision_verifier is not None:
            verified = await self.vision_verifier.verify(prepared.image)
            if verified is not None:
                log.info("OpenRouter vision fallback confirmed waste missed by RF-DETR (%s)", verified["modelVersion"])
                scan = Scan(result=verified, annotated_jpeg=None)
        written: list[str] = []
        who = by.id if by else None
        try:
            async with self.pool.acquire() as connection, connection.transaction():
                repo = MediaRepository(connection)
                photo_id = await self._store(
                    repo, "report", prepared.data, width=prepared.width, height=prepared.height, by=who,
                    position=(prepared.exif_lat, prepared.exif_lon),
                )  # fmt: skip
                written.append(f"report/{photo_id}.jpg")
                annotated_id = None
                if scan.annotated_jpeg:
                    annotated_id = await self._store(
                        repo, "annotated", scan.annotated_jpeg, width=prepared.width, height=prepared.height, by=who
                    )
                    written.append(f"annotated/{annotated_id}.jpg")
                await repo.add_analysis(photo_id, scan.result, annotated_id)
        except Exception:
            # The files were written before the rows: if the rows did not make it, do not leave the files behind.
            await self.storage.remove(BUCKET, written)
            raise
        return ScanOut(media_id=photo_id, annotated_media_id=annotated_id, analysis=scan.result)

    async def upload(self, member: Member, kind: str, raw: bytes) -> MediaOut:
        prepared = prepare(raw)
        async with self.pool.acquire() as connection, connection.transaction():
            repo = MediaRepository(connection)
            media_id = await self._store(
                repo, kind, prepared.data, width=prepared.width, height=prepared.height, by=member.id,
                position=(prepared.exif_lat, prepared.exif_lon),
            )  # fmt: skip
        return MediaOut(id=media_id, kind=kind, mime="image/jpeg", width=prepared.width, height=prepared.height)

    async def _read(self, media_id: UUID):
        row = await MediaRepository(self.pool).get(media_id)
        if row is None:
            raise NotFound("No such photo.")
        data = await self.storage.get(row["bucket"], row["path"])
        if data is None:
            raise NotFound("That photo is no longer stored.")
        return data, row["mime"]

    async def public_file(self, media_id: UUID) -> tuple[bytes, str]:
        if not await MediaRepository(self.pool).public_ok(media_id):
            raise NotFound("No such photo.")
        return await self._read(media_id)

    async def staff_file(self, member: Member, media_id: UUID) -> tuple[bytes, str]:
        repo = MediaRepository(self.pool)
        if member.app_role == "coordinator":
            # Report photos are public; beyond those, a coordinator may open only their own proof, receipts and uploads.
            if not await repo.coordinator_ok(media_id, member.id) and not await repo.public_ok(media_id):
                raise Forbidden("You can only open photos from your own tasks.", code="forbidden")
        elif member.app_role != "manager":
            # An admin (who never sees the programme) and a volunteer may open the report photos anyone can see, but not
            # a receipt or proof of work, even if they somehow learn its id.
            if not await repo.public_ok(media_id):
                raise Forbidden("You can only open report photos.", code="forbidden")
        return await self._read(media_id)
