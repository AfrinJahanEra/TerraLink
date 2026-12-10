# Phase 3: photos and the waste detector

Residents' photos are now sent to the server, checked for waste by the trained detector, and kept. Staff proof-of-work
photos, receipts and a lake's baseline photo are uploaded the same way. This is BACKEND_PLAN §4a plus §6 items 3 and 6.

## What a photo goes through

1. The browser sends the file (`POST /public/reports/photos`, field `photo`). Anything over 10 MB or not JPEG/PNG/WebP
   is shrunk in the browser first, as the local demo always did.
2. The server checks it by its content, not its name: type, 10 MB, a pixel limit read from the header before decoding, and
   the orientation. The GPS position from EXIF is kept **on the server only**; the stored copy has all metadata stripped
   and its longest edge is at most 1600 px.
3. The detector (RF-DETR Nano on onnxruntime, `app/ml/waste_detector.py`) runs in a worker thread, about 60 ms on the dev
   machine and about 160 ms inside the Docker image on this Mac. It returns the same result shape the browser prototype
   gave (`hasWaste`, `confidence`, `detections`, `coverage`, `severity`, `types`, `summary`, `recommendation`), so the
   pages, the PDFs and the Copilot read it unchanged. The `natural` class never counts as waste. If the weights are
   missing the server still starts and the upload says to run `make models`.
4. The photo, the marked-up copy (green boxes) and the analysis are stored together; if anything fails the files are
   removed again.
5. The report names its photos by id (`photo_ids`, at most 3). The server then holds the scan with the report, so the
   manager, the coordinator and the public Explore page all see the same "AI waste check", not a number each browser
   made up. A public report still needs at least one photo that shows waste; staff entering a report for a resident may
   attach none (it is then sent for a field check before it can be verified, as in Phase 2b).

## Endpoints

| | Who | What |
|---|---|---|
| `POST /public/reports/photos` | anyone | a resident's photo: stored and scanned, returns the ids and the analysis |
| `POST /reports/photos` | manager (`community.enter`) | the same, for a report entered on a resident's behalf |
| `POST /media` | signed in (`kind` = `completion`, `receipt` or `baseline`) | proof of work (`tasks.view`), a receipt (`expenses.add`), a lake's baseline (`sites.add`) |
| `GET /public/media/{id}` | anyone | report photos and their marked-up copies, unless the report was rejected. Cacheable. |
| `GET /media/{id}` | signed in | a manager sees everything; a coordinator sees their own uploads, their tasks' proof and their expenses' receipts, and else the public report photos. Private cache. |

Files live on a folder (`STORAGE_DIR`, a Docker volume called `photos`), under `media/<kind>/<uuid>.jpg`. The daily
clean-up (`purge_unattached_media`) now removes unattached files, their marked-up copies and their rows. Schedule it with
the host's cron: `insert into jobs (type) values ('purge_unattached_media');`.

## In the app

- `shared/services/serverPhotos.js` sends and fetches photos; `photoStore.js` uses it in API mode, so every place that
  already showed a photo (reports, tasks, receipts, PDFs) now loads it from the server by id. Satellite images and PDFs
  still live in the browser.
- The scan window (`WasteScanModal`) and the report form call the server. The local demo (no `VITE_API_URL`) is unchanged.
- Completion proof, receipts and a lake's baseline photo are uploaded as they are picked, and the actions name them.
- A manager entering a report for a resident can now attach up to three photos.
- The "AI report (PDF)" is still built in the browser, from the saved analysis and the server's images.

## How it was checked

- Server: 505 tests pass, including the real model on the demo photos (two clean lakes give no waste, three dump photos
  do) and the access rules of every photo endpoint. Frontend: 66 tests, lint, build.
- In a real browser against the real API and the real model: a resident picked a dump photo, saw the detector's result
  (6 areas, 66%, high), sent the report, and found it on Explore with the photo, the marked-up copy and the AI check. The
  PDF built from it. A manager's snapshot carried the photo and the analysis. A coordinator saw the report photo on the
  task (public copy), started the task and submitted a proof photo; the manager and that coordinator can open it, another
  coordinator gets 403, the public 404.
- The Docker image builds, loads the mounted weights as the non-root user, gives the same answers as the host and can write
  to its storage folder.

## Not done, or not checked

- **After-photo cleanup check on the server** (§4a item 4). The coordinator's after photo is still judged by the browser's
  CLIP check. Moving it to the detector needs the before and after comparison and its thresholds (0.55 / 0.30) as settings.
- **Real Supabase sign-in** and a **full `docker compose up`** with the database were not run here; the checks above use
  test tokens against the throwaway database.
- **Receipts and baseline photos** were checked by tests and by the client's unit tests, not by hand in the browser.
- **The weights are not in the repo.** `make models` copies them; the upload to a versioned place (Hugging Face) waits for
  your account.
- The detector is slower in the container than on the host (about 160 ms against 60 ms). It is fine for single photos.
