# Where Should Patrols Go? A Fairer, Evidence-Based View of Chicago Crime

**DSC327 Data Visualization Techniques — Final Lab Project (Fall 2026), Class BDS-6**
**Group G16: Public Safety**

- Athar Ali Khan (CIIT/SP24-BDS-008/ISB)
- Touheed Bhatti (CIIT/SP24-BDS-051/ISB)

Chicago recorded **238,351 reported crimes in calendar year 2025**, far more than any patrol
force can cover uniformly. This project helps allocate limited patrols across districts and
hours **without relying on a single misleading hotspot map**: the dashboard compares raw
counts, per-capita rates, time-of-day/day-of-week patterns, crime mix and arrest outcomes
together, and ranks district-hour priorities with a transparent, adjustable score. It is built
for two stakeholders — a **police commander** deciding where and when to send patrols, and a
**community leader** checking whether their area is over- or under-served relative to its
population.

**GitHub repository:** TO FILL BY TEAM — paste repository URL after pushing (see instructions below)
**Demo video (5 minutes):** TO FILL BY TEAM — paste video link after recording (script: `docs/demo_video_script.md`)

## Approach at a glance

- **Data:** Chicago Crimes (City of Chicago Data Portal, Socrata `ijzp-q8t2`), calendar 2025,
  joined to ACS 5-year population by Community Area (`t68z-cikk`, ACS year 2023, 77 areas) and
  community-area boundaries (`igwz-8jzy`).
- **Sample:** systematic 1-in-3 sample ordered by date and record id (~79k rows), each record
  weighted ×3 so totals estimate the full year; one headline insight validated on the full
  238,351-record set. (The brief allows a documented sample for very large datasets.)
- **Stack:** Python — pandas (preparation), Plotly (charts), Streamlit (dashboard),
  scikit-learn (clustering).
- **Dashboard:** 3 views (Executive Overview, Analytical Exploration, Geographic Detail),
  linked filters (date, district, crime type, arrest outcome), KPI cards with city benchmarks,
  count/per-capita-rate map toggle, drill-down area profiles, clustering of community areas, and a transparent patrol priority score.

## Repository structure

```
.
├── README.md                  <- this file
├── requirements.txt           <- Python dependencies
├── data/
│   ├── chicago_crimes_2025_cleaned.csv  <- cleaned 1-in-3 sample, weight 3 (79,451 rows)
│   ├── community_area_population.csv    <- ACS 2023 population + count/rate ranks (77 areas)
│   ├── community_area_indicators.csv    <- area-level indicators for clustering
│   ├── community_area_clusters.csv      <- KMeans cluster assignment per area
│   ├── patrol_priority.csv              <- ranked district-hour patrol priorities
│   ├── community_areas.geojson          <- community-area boundary polygons
│   ├── data_dictionary.md               <- every column defined
│   └── cleaning_log.md                  <- every cleaning decision + justification
├── scripts/
│   ├── download_data.py       <- download raw data from the Chicago Data Portal
│   ├── prepare_data.py        <- clean, sample (1-in-3, weight 3), join population
│   ├── eda_charts.py          <- generate the 14 exploratory charts in charts/
│   ├── patrol_priority.py     <- clustering + patrol priority score (writes data/*.csv)
│   ├── build_proposal.py      <- rebuild docs/proposal.pdf (2 pages)
│   ├── build_final_report.py  <- rebuild docs/final_report.pdf (14 pages)
│   └── build_slides.py        <- rebuild slides/data_story_presentation.pptx
├── notebooks/
│   └── 01_data_preparation_and_eda.ipynb  <- executed preparation + EDA notebook
├── charts/                    <- 14 exploratory chart PNGs (300 dpi)
├── dashboard/
│   └── app.py                 <- Streamlit dashboard (3 views)
├── docs/
│   ├── proposal.pdf                       <- Phase 1 proposal (2 pages)
│   ├── exploratory_report.md              <- 14 charts, insight + encoding justification each
│   ├── final_report.pdf                   <- final project report, 14 pages (incl. evaluation/ethics)
│   ├── evaluation_and_ethics.md           <- standalone evaluation/ethics/accessibility report
│   ├── dashboard_user_guide.md            <- 1-page dashboard guide
│   ├── usability_test_script_and_template.md
│   ├── demo_video_script.md
│   └── viva_prep.md
└── slides/
    └── data_story_presentation.pptx  <- data-story slides (14, with speaker notes)
```

> `dsc327-g16-chicago-crimes-submission.zip` (next to this folder) is a packaged copy of
> the whole project for submission.

## Setup

Requires Python 3.10+.

```bash
git clone <your-repository-url>
cd dsc327-g16-chicago-crimes
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Reproduce the data pipeline

```bash
python scripts/download_data.py   # downloads 2025 crimes, ACS 2023 population, boundaries
python scripts/prepare_data.py    # cleaning + systematic 1-in-3 sample (weight 3) + joins
```

`download_data.py` needs no API key; it paginates the Socrata API and also fetches full-year
validation aggregates. Raw extracts are large and are not committed to git (see `.gitignore`);
the cleaned sample and lookup tables in `data/` are the committed analysis inputs.

## Run the dashboard
```bash
streamlit run dashboard/app.py
```

Then open the local URL Streamlit prints (usually http://localhost:8501). Start on the
Executive Overview, use the sidebar filters (date range, district, crime type, arrest
outcome), and toggle the map between **count** and **rate per 10,000 residents** — that
comparison is the core of the project.

On Windows, `run_dashboard.bat` in the project root starts the dashboard automatically.

To rebuild the proposal PDF after editing its text in `scripts/build_proposal.py`:

```bash
python scripts/build_proposal.py   # prints problem-statement word count; asserts 2 pages
```

## Deliverables checklist (mapped to the brief)

| # | Brief deliverable | Where it is | Status |
|---|---|---|---|
| 1 | Project proposal (PDF, 2 pages) | `docs/proposal.pdf` | Done |
| 2 | Cleaned dataset + data dictionary (CSV + PDF) | `data/chicago_crimes_2025_cleaned.csv`, `data/data_dictionary.md` | Done |
| 3 | Data preparation & exploratory notebook (.ipynb) | `notebooks/01_data_preparation_and_eda.ipynb` | Done (executed) |
| 4 | Interactive dashboard (hosted link or source + README) | `dashboard/app.py`, this README, `docs/dashboard_user_guide.md` | Done (source; run locally) |
| 5 | Data story (slides or web page) | `slides/data_story_presentation.pptx` | Done |
| 6 | Final project report (PDF, 12–15 pages) | `docs/final_report.pdf` (14 pages) | Done |
| 7 | Evaluation & ethics report (in final report) | final report §8 + `docs/evaluation_and_ethics.md` | Done; usability results TO FILL after testing 3 real users |
| 8 | Demo video (5 minutes) | script: `docs/demo_video_script.md` | Script done; TO FILL: record + paste link |
| 9 | GitHub repository (public/shared, commit history) | this folder is repo-ready | TO FILL: push + paste URL |

Phase coverage: Phase 1 proposal; Phase 2 cleaning + dictionary + cleaning log; Phase 3 at
least 8 exploratory charts (univariate, bivariate, temporal, 2 advanced, 1 geospatial) with
insight captions; Phase 4 dashboard (3 views, ≥4 filters, drill-down, linked views, time
series, map, 4–6 KPI cards); Phase 5 clustering + patrol priority score as decision support;
Phase 6 data story with recommendations per stakeholder; Phase 7 ethics/accessibility
checklists and usability test with 3 users.

## Data sources and licences

| Source | Dataset | URL |
|---|---|---|
| City of Chicago Data Portal — Crimes, 2001 to Present (2025 subset used) | `ijzp-q8t2` | https://data.cityofchicago.org/resource/ijzp-q8t2 |
| City of Chicago Data Portal — ACS 5 Year Data by Community Area (ACS year 2023) | `t68z-cikk` | https://data.cityofchicago.org/resource/t68z-cikk |
| City of Chicago Data Portal — Boundaries: Community Areas | `igwz-8jzy` | https://data.cityofchicago.org/resource/igwz-8jzy |

All three are City of Chicago open data, published for public reuse under the portal's open
data terms; attribution is given here and in the report. Locations are block-level and the
data contain no personally identifiable information. Reported crime reflects reporting and
policing as well as underlying incidence — findings are framed as *recorded demand*
throughout.

Libraries: pandas, Plotly, Streamlit, scikit-learn, ReportLab (proposal PDF) — see
`requirements.txt` for versions.

## To fill by the team before submission

- [ ] GitHub repository URL (top of this README) after pushing — instructions below
- [ ] Demo video link (top of this README) after recording the 5-minute demo
      (script with real numbers: `docs/demo_video_script.md`)
- [ ] Usability test results — run the test with 3 real users and fill
      `docs/usability_test_script_and_template.md` (never fabricate results)

Everything else — data, charts, dashboard, proposal, report, slides — is complete, and the
demo/viva documents already contain the real findings numbers.

## Pushing to GitHub

Create an empty repository on GitHub first (no README/.gitignore, to avoid merge conflicts),
then from the project root:

```bash
git init
git add .
git status                 # check no raw data dumps, venv/, or secrets are staged
git commit -m "DSC327 G16 Chicago Crimes: proposal, pipeline, dashboard, docs"
git branch -M main
git remote add origin <your-repository-url>
git push -u origin main
```

After that, commit early and often with meaningful messages (`git add . && git commit -m "..."
&& git push`) — the brief requires a repository with commit history, and both members should
commit from their own accounts where possible. Make sure `.gitignore` excludes `venv/`,
`__pycache__/`, and raw downloads before the first commit.

## Team contribution

| Work | Athar Ali Khan | Touheed Bhatti |
|---|---|---|
| Problem framing, stakeholders, KPIs | Joint | Joint |
| Data download, cleaning, sampling, population join | Lead | Review |
| Exploratory analysis and charts | Review | Lead |
| Interactive dashboard + patrol priority/clustering | Lead | Review |
| Data story, final report, slides | Review | Lead |
| Evaluation, ethics, usability testing | Joint | Joint |
| Demo video and presentation | Joint | Joint |

Both members can explain every part of the project in the viva, regardless of who led it —
see `docs/viva_prep.md`.
