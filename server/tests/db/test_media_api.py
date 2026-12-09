"""Photo uploads through the real API and database: the resident's scan, staff photos, who may read what, the clean-up."""

import io
from datetime import timedelta

import pytest
from PIL import Image

from app.core.clock import today_in_dhaka
from app.integrations.storage import DiskStorage
from app.ml.waste_detector import Scan, annotate, describe
from app.services.media_cleanup import purge_unattached
from tests.db.test_expenses_api import add, team

BANK = {"lat": 23.8005, "lon": 90.4006}


def photo(colour="red", size=(160, 120)):
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, "JPEG")
    return out.getvalue()


class TestDetector:
    """Stands in for the model: a red picture is waste, anything else is clean. The real one is tested in
    tests/test_waste_detector.py; this keeps these tests about the endpoints, not about pixels."""

    version = "test"

    def detect(self, image):
        if image.getpixel((0, 0))[0] < 200:
            return Scan(result={**describe([], 0.05, model_version="t"), "model": "test-detector"}, annotated_jpeg=None)
        box = {"label": "Plastic and packaging", "confidence": 0.8, "box": {"x": 0.1, "y": 0.1, "w": 0.4, "h": 0.4}}
        result = {**describe([{**box, "klass": "plastic"}], 0.8, model_version="t"), "model": "test-detector"}
        return Scan(result=result, annotated_jpeg=annotate(image, [box]))


@pytest.fixture
def stored(api, tmp_path):
    """The API with the test detector and a throwaway storage folder."""
    api.app.state.storage = DiskStorage(tmp_path)
    api.app.state.detector = TestDetector()
    api.storage = api.app.state.storage
    return api


async def scan(api, colour="red", name="north-bank.jpg", data=None, **headers):
    files = {"photo": (name, photo(colour) if data is None else data, "image/jpeg")}
    return await api.client.post("/api/v1/public/reports/photos", files=files, headers=headers)


def report_form(photos, **changes):
    body = {
        "category": "waste_dumping",
        "description": "Plastic bags and household waste piled along the north bank.",
        "location": BANK,
        "observed_at": today_in_dhaka().isoformat(),
        "reporter_name": "Karim Hossain",
        "reporter_email": "karim@t.test",  # how the clean-up finds the reports these tests make
        "photo_ids": [str(p) for p in photos],
    }
    body.update(changes)
    return body


# --- the resident's photo -----------------------------------------------------------------------------------------------


async def test_a_photo_with_waste_is_stored_scanned_and_comes_back_with_the_result(stored):
    response = await scan(stored)
    body = response.json()
    assert response.status_code == 201, body
    analysis = body["analysis"]
    assert analysis["hasWaste"] and analysis["model"] == "test-detector" and analysis["detections"]
    row = await stored.db.fetchrow("select * from media where id = $1", body["media_id"])
    assert (row["kind"], row["mime"], row["bucket"]) == ("report", "image/jpeg", "media") and row["attached_at"] is None
    assert row["bytes"] == len(await stored.storage.get("media", row["path"])) and (row["width"], row["height"]) == (
        160,
        120,
    )
    marked = await stored.db.fetchrow("select kind from media where id = $1", body["annotated_media_id"])
    assert marked["kind"] == "annotated"
    saved = await stored.db.fetchrow("select * from waste_analyses where media_id = $1", body["media_id"])
    assert saved["has_waste"] and str(saved["annotated_media_id"]) == body["annotated_media_id"]


async def test_a_photo_without_waste_is_stored_with_a_negative_result_and_no_marked_copy(stored):
    body = (await scan(stored, "blue")).json()
    assert body["analysis"]["hasWaste"] is False and body["annotated_media_id"] is None


async def test_the_file_is_checked_by_what_it_contains(stored):
    assert (await scan(stored, data=b"not a picture at all")).json()["error"]["code"] == "photo_unreadable"
    assert (await scan(stored, data=b"")).json()["error"]["code"] == "photo_empty"
    too_big = await scan(stored, data=b"\xff\xd8" + b"0" * (10 * 1024 * 1024))
    assert too_big.status_code == 422 and too_big.json()["error"]["code"] == "photo_too_large"
    assert (
        await stored.db.fetchval(
            "select count(*) from media where uploaded_by is null and created_at > now() - interval '1 minute' and kind = 'report'"
        )
        == 0
    )


async def test_without_the_model_installed_the_resident_is_told_and_nothing_is_stored(api, tmp_path):
    api.app.state.storage, api.app.state.detector = DiskStorage(tmp_path), None
    response = await scan(api)
    assert response.status_code == 503 and response.json()["error"]["code"] == "detector_missing"
    assert not list(tmp_path.rglob("*.jpg"))


async def test_when_the_record_cannot_be_written_the_files_do_not_stay_behind(stored, monkeypatch):
    from app.repositories.media import MediaRepository

    async def broken(self, *args, **kwargs):
        raise RuntimeError("the database refused")

    monkeypatch.setattr(MediaRepository, "add_analysis", broken)
    assert (await scan(stored)).status_code == 500
    assert not list(stored.storage.root.rglob("*.jpg"))


async def test_a_report_goes_through_with_the_scanned_photo_and_carries_what_the_check_found(stored):
    await stored.add_site()
    _, manager = await stored.add_member("Nusrat Jahan", "manager")
    first = (await scan(stored)).json()
    response = await stored.client.post("/api/v1/public/reports", json=report_form([first["media_id"]]))
    assert response.status_code == 201, response.json()
    report_id = response.json()["id"]
    # The photo and its marked-up copy now belong to the report; the report lists only the photo.
    linked = await stored.db.fetch("select id, kind from media where linked_id = $1 order by kind", report_id)
    assert [r["kind"] for r in linked] == ["annotated", "report"]
    snapshot = (await stored.client.get("/api/v1/workspace", headers=stored.headers(manager))).json()
    record = next(r for r in snapshot["communityReports"] if r["id"] == report_id)
    assert record["photos"] == [{"id": first["media_id"]}]
    ai = record["aiAnalysis"]
    assert ai["hasWaste"] and ai["severity"] and ai["regions"] == 1 and ai["photos"][0]["photoId"] == first["media_id"]
    assert ai["photos"][0]["annotatedPhotoId"] == first["annotated_media_id"] and ai["photos"][0]["name"] == "Photo 1"
    public = next(r for r in (await stored.client.get("/api/v1/public/reports")).json() if r["id"] == report_id)
    assert public["photo_ids"] == [first["media_id"]] and public["ai_analysis"]["hasWaste"]


async def test_a_report_whose_photos_show_no_waste_is_refused_and_one_that_does_is_not(stored):
    clean = (await scan(stored, "blue")).json()["media_id"]
    refused = await stored.client.post("/api/v1/public/reports", json=report_form([clean]))
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "no_waste_in_photos"
    dirty = (await scan(stored)).json()["media_id"]
    accepted = await stored.client.post("/api/v1/public/reports", json=report_form([clean, dirty]))
    assert accepted.status_code == 201


# --- reading photos back ------------------------------------------------------------------------------------------------


async def test_the_public_can_open_report_photos_and_the_marked_copy_but_only_while_the_report_is_not_rejected(stored):
    _, manager = await stored.add_member("Nusrat Jahan", "manager")
    body = (await scan(stored)).json()
    for key in ("media_id", "annotated_media_id"):  # waiting to be used: readable by whoever holds the id
        opened = await stored.client.get(f"/api/v1/public/media/{body[key]}")
        assert opened.status_code == 200 and opened.headers["content-type"] == "image/jpeg"
        assert opened.content[:2] == b"\xff\xd8" and "immutable" in opened.headers["cache-control"]
    report_id = (await stored.client.post("/api/v1/public/reports", json=report_form([body["media_id"]]))).json()["id"]
    assert (await stored.client.get(f"/api/v1/public/media/{body['media_id']}")).status_code == 200
    rejected = await stored.client.post(
        f"/api/v1/reports/{report_id}/review", json={"status": "rejected", "note": "Not a lake"},
        headers=stored.headers(manager),
    )  # fmt: skip
    assert rejected.status_code == 200
    assert (await stored.client.get(f"/api/v1/public/media/{body['media_id']}")).status_code == 404
    assert (
        await stored.client.get(f"/api/v1/media/{body['media_id']}", headers=stored.headers(manager))
    ).status_code == 200


async def test_only_report_photos_are_public_and_an_unknown_id_is_not_found(stored):
    _, manager = await stored.add_member("Nusrat Jahan", "manager")
    photo_id = (await stored.client.post(
        "/api/v1/media", data={"kind": "receipt"}, files={"file": ("r.jpg", photo(), "image/jpeg")},
        headers=stored.headers(manager),
    )).json()["id"]  # fmt: skip
    assert (await stored.client.get(f"/api/v1/public/media/{photo_id}")).status_code == 404  # a receipt is not public
    assert (await stored.client.get("/api/v1/public/media/00000000-0000-4000-8000-000000000000")).status_code == 404
    assert (await stored.client.get("/api/v1/public/media/not-an-id")).status_code == 422


# --- staff photos -------------------------------------------------------------------------------------------------------


async def upload(api, who, kind, **extra):
    return await api.client.post(
        "/api/v1/media", data={"kind": kind}, files={"file": ("p.jpg", extra.get("data", photo()), "image/jpeg")},
        headers=api.headers(who),
    )  # fmt: skip


async def test_a_coordinator_uploads_a_receipt_that_an_expense_then_uses(stored):
    t = await team(stored)
    response = await upload(stored, t.coord, "receipt")
    assert response.status_code == 201, response.json()
    media = response.json()
    assert media["kind"] == "receipt" and media["mime"] == "image/jpeg"
    row = await stored.db.fetchrow("select uploaded_by, attached_at from media where id = $1", media["id"])
    assert row["uploaded_by"] == t.coord_id and row["attached_at"] is None
    spent = await add(stored, t.coord, t, 400, receipt=False, receipt_media_id=media["id"])
    assert spent.status_code == 201, spent.json()
    assert await stored.db.fetchval("select attached_at is not null from media where id = $1", media["id"])


async def test_who_may_upload_each_kind(stored):
    t = await team(stored)
    assert (await upload(stored, t.coord, "completion")).status_code == 201
    assert (await upload(stored, t.manager, "baseline")).status_code == 201
    forbidden = await upload(stored, t.coord, "baseline")
    assert forbidden.status_code == 403 and forbidden.json()["error"]["code"] == "forbidden"
    assert (await upload(stored, t.manager, "annotated")).status_code == 422  # kinds the server makes itself
    unsigned = await stored.client.post("/api/v1/media", data={"kind": "receipt"}, files={"file": ("p.jpg", photo())})
    assert unsigned.status_code == 401
    assert (await upload(stored, t.coord, "receipt", data=b"junk")).json()["error"]["code"] == "photo_unreadable"


async def test_a_coordinator_opens_only_their_own_proof_and_receipts_and_the_manager_opens_any(stored):
    t = await team(stored)
    mine = (await upload(stored, t.coord, "receipt")).json()["id"]
    theirs = (await upload(stored, t.other, "receipt")).json()["id"]
    assert (await stored.client.get(f"/api/v1/media/{mine}", headers=stored.headers(t.coord))).status_code == 200
    refused = await stored.client.get(f"/api/v1/media/{theirs}", headers=stored.headers(t.coord))
    assert refused.status_code == 403
    opened = await stored.client.get(f"/api/v1/media/{theirs}", headers=stored.headers(t.manager))
    assert opened.status_code == 200 and opened.headers["cache-control"].startswith("private")
    assert (await stored.client.get(f"/api/v1/media/{mine}")).status_code == 401


async def test_a_coordinator_opens_the_proof_photos_of_their_own_task_after_the_manager_uploaded_none_of_them(stored):
    t = await team(stored)
    headers = stored.headers(t.coord)
    await stored.client.post(f"/api/v1/tasks/{t.task}/status", json={"status": "in_progress"}, headers=headers)
    mine = (await upload(stored, t.coord, "completion")).json()["id"]
    sent = await stored.client.post(
        f"/api/v1/tasks/{t.task}/submissions",
        json={"summary": "Cleared the bank.", "completed_on": today_in_dhaka().isoformat(), "photo_ids": [mine]},
        headers=headers,
    )
    assert sent.status_code == 201, sent.json()
    # The manager sees them in the snapshot and a coordinator on the task still can; another coordinator cannot.
    assert (await stored.client.get(f"/api/v1/media/{mine}", headers=stored.headers(t.manager))).status_code == 200
    assert (await stored.client.get(f"/api/v1/media/{mine}", headers=headers)).status_code == 200
    assert (await stored.client.get(f"/api/v1/media/{mine}", headers=stored.headers(t.other))).status_code == 403


async def test_a_coordinator_may_open_report_photos_which_are_public_anyway(stored):
    t = await team(stored)
    shot = (await scan(stored)).json()["media_id"]
    await stored.client.post("/api/v1/public/reports", json=report_form([shot]))
    assert (await stored.client.get(f"/api/v1/media/{shot}", headers=stored.headers(t.coord))).status_code == 200


async def test_a_manager_scans_a_photo_a_resident_handed_over_and_enters_the_report_with_it(stored):
    t = await team(stored)
    refused = await stored.client.post(
        "/api/v1/reports/photos", files={"photo": ("p.jpg", photo(), "image/jpeg")}, headers=stored.headers(t.coord)
    )
    assert refused.status_code == 403
    scanned = await stored.client.post(
        "/api/v1/reports/photos", files={"photo": ("p.jpg", photo(), "image/jpeg")}, headers=stored.headers(t.manager)
    )
    assert scanned.status_code == 201, scanned.json()
    uploader = await stored.db.fetchval("select uploaded_by from media where id = $1", scanned.json()["media_id"])
    assert uploader == t.manager_id
    entered = await stored.client.post(
        "/api/v1/reports", json=report_form([scanned.json()["media_id"]]), headers=stored.headers(t.manager)
    )
    assert entered.status_code == 201, entered.json()
    row = await stored.db.fetchrow(
        "select submitted_via, has_photo_evidence from community_reports where id = $1", entered.json()["id"]
    )
    assert (row["submitted_via"], row["has_photo_evidence"]) == ("staff", True)


# --- the daily clean-up -------------------------------------------------------------------------------------------------


async def test_photos_nobody_used_are_deleted_with_their_files_after_a_day_and_used_ones_stay(stored):
    abandoned = (await scan(stored)).json()
    used = (await scan(stored)).json()
    await stored.client.post("/api/v1/public/reports", json=report_form([used["media_id"]]))
    ids = [abandoned["media_id"], abandoned["annotated_media_id"], used["media_id"], used["annotated_media_id"]]
    paths = {
        str(r["id"]): r["path"]
        for r in await stored.db.fetch("select id, path from media where id::text = any($1)", ids)
    }
    await stored.db.execute(
        "update media set created_at = now() - interval '30 hours' where id::text = any($1)", ids
    )  # all of them are old now
    result = await purge_unattached(stored.db, stored.storage.remove, keep_for=timedelta(hours=24))
    assert result["removed"] == 1  # only the abandoned photo: the used one is attached
    assert await stored.storage.get("media", paths[abandoned["media_id"]]) is None
    assert await stored.storage.get("media", paths[abandoned["annotated_media_id"]]) is None  # its marked copy too
    assert await stored.storage.get("media", paths[used["annotated_media_id"]]) is not None
    assert await stored.storage.get("media", paths[used["media_id"]]) is not None
    assert not await stored.db.fetchval("select 1 from media where id = $1", abandoned["media_id"])
    assert await stored.db.fetchval("select 1 from media where id = $1", used["media_id"])
    assert not await stored.db.fetchval("select 1 from media where id = $1", abandoned["annotated_media_id"])
