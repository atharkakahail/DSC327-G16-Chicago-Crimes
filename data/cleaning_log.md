# Cleaning Log — G16 Public Safety (Chicago Crimes)

**Team:** Athar Ali Khan (CIIT/SP24-BDS-008/ISB) and Touheed Bhatti (CIIT/SP24-BDS-051/ISB)  
**Course:** DSC327 Data Visualization Techniques, Fall 2026  
**Group:** G16 — Public Safety (Chicago Crimes)

## Sources and period

City of Chicago Data Portal (accessed 2026-12-26): Chicago Crimes, dataset `ijzp-q8t2` (https://data.cityofchicago.org/resource/ijzp-q8t2.json); ACS 5 Year Data by Community Area, dataset `t68z-cikk`, `acs_year=2023` (https://data.cityofchicago.org/resource/t68z-cikk.json); Boundaries – Community Areas, dataset `igwz-8jzy` (https://data.cityofchicago.org/resource/igwz-8jzy.json).

Analytic period: **calendar year 2025**. The full-year count returned by the
API was **238,351 records**; all of them were downloaded
(`scripts/download_data.py`, paginated at 50,000 rows, ordered by `date, id`).

## Sampling design

A **deterministic systematic 1-in-3 sample** was drawn from the complete,
date-ordered 2025 frame: every 3rd record starting at index 0, giving
**sample n = 79,451** with `sample_weight = 3` on every row.
Systematic sampling over a time-ordered frame spreads the sample evenly
across the year, so monthly/hourly patterns are preserved. **Every count and
rate in the charts, dashboard and report is a weighted estimate for 2025**
(sum of `sample_weight`) unless explicitly labelled "sample n". The weighted
total is 238,353 vs the full-set 238,351
(difference of 2, from rounding the sample size up).

## Before / after counts

| Stage | Rows |
|---|---|
| Raw 2025 records downloaded | 238,351 |
| After 1-in-3 systematic sample | 79,451 |
| Dropped: unparseable or non-2025 date | 0 |
| Dropped: duplicate `id` | 0 (raw file had 0 duplicate ids) |
| **Cleaned analytic file** | **79,451** (weighted total 238,353) |

Duplicate `case_number` values: 22 in the raw
file, 3 in the sample. These were
**kept**: distinct incident records (different `id`) can legitimately share a
case number, and dropping them would under-count incidents.

## Decisions and justification

1. **Dates** parsed to datetime; `year`, `month`, `hour`, `weekday`,
   `weekday_num` (0 = Monday) and `is_weekend` derived. No unparseable dates.
   Sample date range: 2025-01-01 00:00:00 to 2025-12-31 23:58:00.
2. **Text fields** (`primary_type`, `description`, `location_description`,
   `case_number`) trimmed and upper-cased so grouping is not split by casing
   or stray whitespace.
3. **Crime category**: `primary_type` grouped into 6 analytic categories —
   *Violent* (battery, assault, robbery, homicide, criminal sexual assault,
   sex offence, kidnapping, intimidation, stalking, offence involving
   children, human trafficking); *Property* (theft, motor vehicle theft,
   burglary, criminal damage, arson, criminal trespass); *Fraud & deception*
   (deceptive practice); *Drugs & weapons* (narcotics, other narcotic
   violation, weapons violation, concealed carry licence violation);
   *Public order* (public peace violation, liquor law violation, prostitution,
   gambling, obscenity, public indecency, interference with public officer);
   *Other* (other offence, non-criminal). Every observed primary type mapped;
   no unmapped types remained. The original `primary_type` is retained, so no
   information is lost.
4. **District** kept as a zero-padded string (e.g. `'014'`); no missing values
   in the sample. Small special districts 031 (15 weighted)
   and 061 are retained and flagged by their tiny counts rather than merged.
5. **Community area**: codes outside 1–77 treated as missing. This affected
   96 sampled records, almost all carrying the
   invalid source code 0 (327 such records in the full file), plus
   9 records with no code in the raw file.
   Records are **kept with the field missing** (flagged by empty
   `community_area`/`community_area_name`/`population`) and excluded only from
   community-area breakdowns — dropping them would bias citywide totals.
6. **Coordinates**: latitude/longitude coerced to numeric; points outside a
   generous Chicago bounding box (lat 41.60–42.05, lon −87.98 to −87.50) set to
   missing. In the sample, 1,157 records
   (1.46%) had no coordinates
   and 0 had coordinates outside the box.
   `has_valid_coords` flags usable points; records are kept for all
   non-spatial analysis.
7. **Population merge**: ACS `community_area` is a *name*, crime data carry a
   *code*, so the boundary table (igwz-8jzy) supplied code → name and the ACS
   table was joined on normalised name (upper-case, punctuation removed).
   All 77 areas matched; ACS city total = 2,647,621.
   Rate = weighted incidents ÷ population × 10,000.
8. **GeoJSON**: community-area polygons saved to
   `data/community_areas.geojson` (77 features, properties `area_numbe` and
   `community`, coordinates rounded to 5 decimals ≈ 1 m; file ≈ 1.2 MB).

## Missingness in the cleaned sample (n = 79,451)

| Column | Missing n | Missing % |
|---|---|---|
| district | 0 | 0.000% |
| ward | 1 | 0.001% |
| community_area | 100 | 0.126% |
| community_area_name | 100 | 0.126% |
| population | 100 | 0.126% |
| latitude | 1,157 | 1.456% |
| longitude | 1,157 | 1.456% |
| location_description | 395 | 0.497% |

Raw-file missingness for comparison: district 0,
ward 1, community_area 9,
latitude/longitude 3,479 each,
location_description 1,259.

## Full-set validation

Headline estimates were checked against aggregate queries over the **full**
2025 set (not the sample):

- Total: weighted estimate 238,353 vs full
  238,351 (+0.001%).
- Top district: **008** in both the sample estimate
  and the full set.
- District counts: largest absolute percentage error among districts with
  >1,000 full-set incidents was **3.17%**
  (the two tiny special districts 031/061 have larger percentage errors on
  very small bases and are not used for patrol conclusions).
- Peak hour: hour **0** in both; weighted estimate
  16,869 vs full count 16,860.

The sampling design therefore reproduces the full-set headlines closely;
remaining differences are ordinary sampling variation.

## Known limitations

- **Reporting and recording bias**: these are incidents reported to / recorded
  by police, not all crime that occurred. Willingness to report and police
  proactivity (e.g. narcotics enforcement) shape the counts, especially
  arrest-driven categories.
- **Midnight timestamp artifact**: hour 0 is the single largest hour
  (7.1% of weighted incidents), but
  54.7% of hour-0 records are stamped
  exactly 00:00 (3.87% of all records),
  consistent with a default time when the exact time is unknown. Patrol
  conclusions should not treat midnight as a genuine spike; the genuine
  peak is the afternoon (see exploratory report).
- **ACS vintage**: denominators are ACS 2023 5-year estimates applied to 2025
  incidents — the latest community-area release available in the portal — so
  rates are approximate and smooth over 2019–2023 population change.
- **Resident vs daytime population**: rates use resident population. The Loop
  (rank 4 by count, 3 by rate,
  2,193 per 10,000 residents) and other downtown areas
  host far more workers/visitors than residents, inflating their per-resident
  rates. Conversely, Fuller Park has the highest rate
  (3,143 per 10,000) on a very small resident base
  (2,186), so its rate is volatile. This is exactly why
  the project contrasts counts and rates instead of using one hotspot map.
- **Geocoding**: ~1.46% of sampled incidents lack coordinates (block-level
  addresses are also privacy-masked in the source), so point-density maps
  slightly under-represent those incidents.


