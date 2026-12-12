# Water atlas

The water atlas is a page that anyone can open, from the landing page or from the **Atlas** tab of any staff role (`/atlas`).
It has two views:

- **Bangladesh**: a map of the 64 districts, coloured by water share, permanent water, change, or water lost since
  1984. A timeline runs through the years, or through the months of each year, with play and pause. Picking a district
  shows its history.
- **Dhaka**: the city's water map for every year over satellite imagery, the change from 1984 to 2021, residents'
  reports up to the chosen year, and the five pilot lakes. Picking a lake shows it month by month: open water with its
  uncertainty, floating plants and debris (with the patches mapped), and the reports made there.

The page reads static files in `app/public/atlas`, so it works on Vercel without the API. Residents' reports come from
the public report list (the API when `VITE_API_URL` is set, otherwise this browser's data).

## The data

| File | What | Source | Built by |
|---|---|---|---|
| `districts.geojson` | 64 district outlines, area, label point | geoBoundaries (BBS, OCHA ROAP), CC BY 3.0 IGO | `boundaries` |
| `country.json` | Water per district and year: permanent, seasonal, unseen and (Landsat) covered area, in km²; water lost and gained 1984–2021 | Earth Engine | `country` |
| `country-monthly.json` | Water and unseen area per district and month | Earth Engine | `country` |
| `dhaka.json`, `dhaka/*.png` | Central Dhaka's water map for each year and source, the 1984–2021 change map, and its figures | Earth Engine | `dhaka`, `country` |
| `lakes.json`, `lakes/<id>.json` | Each pilot lake every month: water ± uncertainty, plants and debris shares, the patches found | Sentinel-2 on AWS + the satellite waste model | `lakes` |

**Two satellite records, never mixed in one figure.**

- **Landsat** (JRC Global Surface Water v1.4, 30 m) covers 1985–2021, with its own yearly classes.
- **Sentinel-2** (Dynamic World V1, 10 m) covers 2016–2025. Each month gets one map, from the most common label of that
  month's clear views. The JRC rule is then applied to those maps: a place is *permanent* water when it was water in
  every month it could be seen, and *seasonal* when only in some.

Both are summed per district at 30 m. The overlap years, 2016–2021, show how far the two records agree.

**Unseen areas are never guessed.** Clouds hide much of the monsoon. When more than a quarter of the area a record
covers is unseen in a year (half of it in a month), the map greys the district out and the national total leaves it out.

**What "covered" means.** Landsat's yearly layer only covers places that have ever held water; land that never has is
left out of it (about a quarter of Bangladesh). So its unseen area is judged against that covered area, stored as
`extent`, not against the whole district. Sentinel-2 covers every district, so it has no `extent`. The Landsat archive
over Bangladesh has real gaps: 1985–1987 and 1995–1998 are mostly or entirely unseen, and a few other years, such as
1992 and 1994, are patchy. From 1999 on it is solid.

**Seasonal water is not only lakes and rivers.** It includes monsoon floodplains, the north-east haors, and rice
fields flooded for planting, which Sentinel-2 counts as water. For the same reason, Sentinel-2 finds two to three times
the water Landsat does in the years both cover (2016–2021), so the page never compares one record with the other. In
2021 Landsat's total, 18,286 km², is close to the 18,290 km² usually given for Bangladesh's water area.

**What is not counted.** The official district lines leave out the widest channels of the lower Meghna and the
estuary, so that water belongs to no district.

**Lakes** use the app's own methods, so a lake month here and a satellite comparison in the app agree:

- Water is NDWI above 0 inside the outline plus 10 m (`app.integrations.satellite`), from the clearest scene of the
  month in which the lake can be seen.
- Floating plants and debris come from the satellite waste model (`app.ml.satellite_waste`), as shares of the lake's
  visible pixels. They are only reported when at least 60% of the lake was visible.
- Gol Talab is under 1 ha, so it is not measured, as in the rest of the app.

**Which lake figures are shown.** Satellite water is only trusted where it can be checked:

- **A lake is followed from space** only if two conditions hold. First, the app's water measure and ESA's own water layer
  (the scene classification) agree on at least 75% of the water in a typical month. Second, at least half its clear
  months are of full quality. In the first build, Hatirjheel (94% agreement) and Gulshan–Baridhara (87%) pass.
  Dhanmondi (55%) and Ramna (3%) do not: they are narrow, shaded by trees or green with algae, so at 10 m their water
  cannot be told from the banks. The page says so and gives no change or waste figures for them; their raw
  measurements stay behind a "show anyway" button.
- **Only months of full quality** draw the water line and are compared year on year. A month of limited quality (part of
  the lake under cloud, or the two water estimates disagree) is a faint dot. Such months produced the false "lake almost
  empty" readings, for example Hatirjheel at 0.6 ha in March 2026, when the two estimates agreed on 1%.
- **Waste shares** are shown only in months of full quality at a followed lake. Debris is labelled *possible*: the model
  was trained on sea scenes and has not been checked on the ground in Dhaka.

## Building and refreshing

From `server/`, with Docker not needed:

```bash
uv run --no-project --python 3.12 --with-requirements requirements.txt -- python -m scripts.atlas all
```

`all` runs `boundaries`, `lakes`, `country` and `dhaka`, then `validate`. Each step can also run on its own. Every
measured lake-month and every Earth Engine year is cached in `server/.cache/atlas` (not in git), so a re-run only
fetches what is new.

- **Every month:** run `lakes`. It adds last month for each lake, which takes a minute or two.
- **Once a year, in January:** add the finished year to `DW_YEARS` in `scripts/atlas/__main__.py`, then run `country`
  and `dhaka`.

The lake step reads the satellite waste model from `MODEL_DIR` (default `server/models`; see `ml/fetch_models.py`).
Without it, lakes get water only.

**Earth Engine** needs `GEE_PROJECT` and `GEE_SERVICE_ACCOUNT_JSON` in `server/.env`:

1. Register the Cloud project for noncommercial use at `console.cloud.google.com/earth-engine/configuration`.
2. In IAM, give the service account **Earth Engine Resource Writer** and **Service Usage Consumer**. Without them every
   call fails with "Permission 'earthengine.computations.create' denied".
3. Keep the key file outside the repository. `.gitignore` also refuses Google key files in the repository root.

A whole-country year is too big for one interactive request, so each year is summed district by district (65 small
requests, in parallel, about 15 s for Landsat and 30 s for Sentinel-2). The full history is 37 Landsat years and 10
Sentinel-2 years; it is built once and cached, so a yearly refresh adds one year of each. The Dhaka map frames are
downloaded two at a time with a back-off, because Earth Engine answers 429 to many picture requests at once.

## Checks

- `tests/test_atlas_pipeline.py` covers months, district simplification (neighbours keep a shared border with no gap or
  overlap), lake summaries, and the validation rules. It also checks that the lake image boxes match the app's, and that
  the committed files in `app/public/atlas` pass validation.
- `app/src/domain/__tests__/atlas.test.js` covers the map colours, the timeline, the rules for unseen areas, lake
  year-on-year changes, and which reports are shown when.

## Credits shown on the page

- Pekel et al. (2016), *Nature* 540 (JRC Global Surface Water).
- Brown et al. (2022), *Scientific Data* 9 (Dynamic World, CC BY 4.0).
- Contains modified Copernicus Sentinel data.
- Boundaries from geoBoundaries (BBS, OCHA ROAP, CC BY 3.0 IGO).
- Imagery © Esri, Maxar, Earthstar Geographics.
- Lake outlines © OpenStreetMap contributors.
