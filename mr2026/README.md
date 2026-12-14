# INSPIRE Monitoring Indicators Calculator

This repository computes the **INSPIRE monitoring indicators** for one country (or one national/regional catalogue) starting from the metadata published in its CSW discovery service.

The pipeline is driven by `calculate.sh`. It harvests every ISO 19139 metadata record from the selected catalogue, analyses the records offline, checks whether the view and download services they point to are reachable, writes every indicator into `summary.xlsx`, and finally prints a dashboard of the results in the terminal.

## Business context

[INSPIRE](https://inspire.ec.europa.eu/) (Directive 2007/2/EC) is the EU legal framework for sharing spatial (geographic) data across public authorities. Every Member State has to make its spatial data sets **discoverable** (metadata), **viewable** and **downloadable** (network services) and **interoperable** (harmonised data models), and has to report every year on how far it has got.

That yearly report is the *INSPIRE monitoring*. It is a set of indicators that measure:

| Family | Question answered |
|--------|-------------------|
| **DSi1.x** | How many data sets and services exist, and which ones matter most? (availability) |
| **DSi2.x** | How many data sets are declared conformant to the interoperability rules? |
| **NSi2.x** | Can users actually see and download the data through working services? (accessibility) |
| **NSi4.x** | How many network services are declared conformant to the network services rules? |

Today these values are computed by the European Commission directly from the metadata harvested by the INSPIRE Geoportal. This tool reproduces that calculation locally. A national contact point can then:

- check the figures that will appear in the official monitoring before they are published;
- find out why an indicator is low, for example missing keywords, a wrong conformity declaration or broken service URLs;
- measure the effect of a metadata clean-up immediately, without waiting for the next Geoportal harvest.

## Requirements

- Python 3.8 or later
- Python packages: `requests` and `lxml` (see [Installation](#installation))
- A Bash shell to run `calculate.sh` (Linux, macOS, WSL or Git Bash on Windows)
- Network access to the CSW catalogue and to the view/download service URLs

The analysis scripts (`1_...` to `17_...`), `display_results.py`, `save_summary.py` and `xlsx_summary.py` use only the Python standard library.

### Third-party libraries

Only two scripts need packages that are not part of the standard library:

| Package | Used by | Purpose |
|---------|---------|---------|
| [`requests`](https://pypi.org/project/requests/) | `0_download_csw_iso19139.py`, `10_accessibility.py` | HTTP calls to the CSW catalogue and to the view/download services |
| [`lxml`](https://pypi.org/project/lxml/) | `10_accessibility.py` | Fast XML parsing of the metadata records (XPath on `gmd:URL`) |

### Installation

Check that Python and pip are available:

```bash
python3 --version
python3 -m pip --version
```

**Option 1 – virtual environment (recommended).** The packages are installed only for this project and do not affect the system Python.

Linux / macOS / WSL:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install requests lxml
```

Windows (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
py -m pip install --upgrade pip
py -m pip install requests lxml
```

Activate the environment again (`source .venv/bin/activate`) every time you open a new terminal, before running `calculate.sh`.

**Option 2 – current user, without a virtual environment:**

```bash
python3 -m pip install --user requests lxml
```

**Option 3 – system packages (Debian / Ubuntu).** Recent distributions block `pip install` outside a virtual environment ("externally-managed-environment" error). In that case use Option 1 or the distribution packages:

```bash
sudo apt update
sudo apt install python3-requests python3-lxml
```

If `pip install lxml` fails because no pre-built wheel exists for your platform, install the build dependencies first (`sudo apt install libxml2-dev libxslt1-dev python3-dev` on Debian/Ubuntu) and try again.

To make an installation reproducible on another machine, pin the versions you tested, for example `python3 -m pip freeze > requirements.txt`, then `python3 -m pip install -r requirements.txt` on the other machine.

### Verify the installation

```bash
python3 -c "import requests, lxml; print('requests', requests.__version__); print('lxml', lxml.__version__)"
```

If the command prints the two versions without errors, the pipeline is ready to run.

## Usage

```bash
./calculate.sh
```

The run is interactive:

1. `0_download_csw_iso19139.py` shows the list of countries read from `countries_config.csv`. You choose one by number or by country code.
2. If a previous download is already present, the script asks whether to resume it or delete it (see [step 0](#0_download_csw_iso19139py--metadata-harvesting)).
3. All the other steps run without user input.

All scripts must be run from the repository root, because they use relative paths (`metadata/`, `view/`, `download/`, `summary.xlsx`).

## Repository layout

| Path | Purpose |
|------|---------|
| `calculate.sh` | Runs the whole pipeline in order |
| `countries_config.csv` | List of countries and their CSW endpoint (`COUNTRY,SERVICE_URL`) |
| `0_download_csw_iso19139.py` | Harvests the metadata from the CSW |
| `1_...` to `17_...` | One script per indicator |
| `10_accessibility.py` | Link checker for the NSi2.x accessibility indicators |
| `display_results.py` | Prints the indicators stored in `summary.xlsx` |
| `save_summary.py` | Saves a copy of `summary.xlsx` named after the analysed country (e.g. `IT.xlsx`) |
| `xlsx_summary.py` | Helper module that writes single cells of `summary.xlsx` |
| `summary.xlsx` | Report workbook. Every script writes its result in a fixed cell |
| `<COUNTRY>.xlsx` | Copy of `summary.xlsx` with the results of one country (e.g. `IT.xlsx`), created at the end of the run |
| `summary.csv` | Aggregated output of the accessibility check |
| `removed/` | Older NSi2 scripts, no longer used (they are also commented out in `calculate.sh`) |

Generated at run time:

| Path | Content |
|------|---------|
| `metadata/part_XXXX/*.xml` | Harvested ISO 19139 records, 500 per sub-folder |
| `metadata/GetCapabilities.xml` | Capabilities document of the CSW |
| `metadata/download_state.json`, `metadata/download_journal.jsonl` | Progress files that let an interrupted harvest resume |
| `view/`, `download/` | Results and logs of the link checker |
| `.accessibility_complete` | Marker written when the link checker finishes |

## Pipeline overview

```
calculate.sh
 ├─ 0_download_csw_iso19139.py   CSW  ──►  metadata/*.xml       (B1, B2)
 ├─ 1 … 5   DSi1.1 – DSi1.5      counts                         (B7 – B11)
 ├─ 6 … 9   DSi2, DSi2.1 – 2.3   data set conformity %          (B18 – B21)
 ├─ 13 … 17 NSi4, NSi4.1 – 4.4   network service conformity %   (B29 – B33)
 ├─ 10_accessibility.py          NSi2, NSi2.1, NSi2.2 %         (B24 – B26)
 ├─ display_results.py           terminal dashboard
 └─ save_summary.py              summary.xlsx ──► <COUNTRY>.xlsx
```

Steps 1 to 17 do not access the network. They only read the XML files in `metadata/`, so they can be re-run at any time, for example after editing the logic, without harvesting again.

---

## Step-by-step description

### `calculate.sh`

A plain sequence of `python3` calls. It clears the terminal and runs the scripts in the order shown above. The order matters in only two places: `0_download...` has to run first, and `display_results.py` and `save_summary.py` have to run last, after every indicator has been written. The NSi2 lines that point to the old scripts in `removed/` are commented out, because `10_accessibility.py` now computes those indicators.

### `0_download_csw_iso19139.py` – metadata harvesting

**What it does**

1. Reads `countries_config.csv` and shows a menu. Common URL typos are fixed: missing scheme, wrong number of slashes, spaces and quotes. The query string of the URL is removed, because the script adds its own parameters.
2. Prepares the `metadata/` folder:
   - **Interrupted download of the same endpoint**: you can *Resume*, *Start again from scratch* or *Cancel*.
   - **Completed download, or a download of a different endpoint**: the script asks for confirmation before deleting it. Old and new records must never be mixed, because every analysis script reads *all* files in `metadata/`.
   - When deletion is confirmed, the `part_XXXX` sub-folders, the progress files and the `view/` and `download/` folders of the link checker are deleted.
3. Sends a `GetCapabilities` request, saves the response as `metadata/GetCapabilities.xml` and checks that the server advertises the ISO 19139 (GMD) output schema. If it does not, the script stops. It does not fall back to Dublin Core records, because those cannot be used for the indicators.
4. Detects which `typeNames` value the server accepts: `gmd:MD_Metadata` first, then `csw:Record`. Some catalogues, for example the Italian RNDT, accept only the second one.
5. Pages through `GetRecords` with 100 records per page and saves every `gmd:MD_Metadata` record as a separate XML file named after its `fileIdentifier`. Records that come back twice (unstable server ordering) are saved once. Pagination follows the `nextRecord` attribute. If the server ignores `startPosition`, the loop stops.
6. Writes the endpoint URL to **B1** and the harvest date/time to **B2** of `summary.xlsx`.

**Robustness**

Every file is written to a temporary file and then renamed. Every saved record is logged in a journal, and the paging position is saved after each page. After a crash, a network error or Ctrl+C, the next run resumes from the last complete page and re-downloads only what was not fully saved.

### DSi1.x – Availability of spatial data and services

These are **counts**, not percentages. They describe the size of the national INSPIRE "inventory". All five scripts read the resource type from `gmd:hierarchyLevel/gmd:MD_ScopeCode/@codeListValue` or from keywords. They skip `GetCapabilities.xml` and report files that cannot be parsed as warnings without stopping.

| Script | Indicator | Cell | Business meaning | How it is computed |
|--------|-----------|------|------------------|--------------------|
| `1_calculate_DSi1.1.py` | **DSi1.1** | B7 | Number of spatial data sets made available under INSPIRE | Records whose scope code is `dataset` or `series` |
| `2_calculate_DSi1.2.py` | **DSi1.2** | B8 | Number of spatial data services | Records whose scope code is `service` |
| `3_calculate_DSi1.3.py` | **DSi1.3** | B9 | Number of **priority data sets**. These are the data sets the Commission identified as most relevant for EU environmental reporting (air quality, water, nature protection, and so on). Member States are asked to make them available first | Records with a keyword that is either an anchor pointing to `http://inspire.ec.europa.eu/metadata-codelist/PriorityDataset` or the text `INSPIRE priority data set` (case and spacing are ignored) |
| `4_calculate_DSi1.4.py` | **DSi1.4** | B10 | Number of records with a **regional** spatial scope | Keyword that is either an anchor to `.../SpatialScope/regional`, or the text `Regional` inside a keyword block whose thesaurus title is `Spatial scope` |
| `5_calculate_DSi1.5.py` | **DSi1.5** | B11 | Number of records with a **national** spatial scope | Same rule as DSi1.4, with `.../SpatialScope/national` and `National` |

DSi1.4 and DSi1.5 show the territorial coverage of the data. National data sets usually cover the whole country. Regional ones are produced by sub-national authorities.

### DSi2.x – Conformity of spatial data sets

The business question is: **what share of the data sets is declared compliant with the interoperability rules?** Those rules are Commission Regulation (EU) **No 1089/2010**. It defines harmonised data models, so that, for example, hydrography from two neighbouring countries can be combined directly. Conformity is the most demanding INSPIRE obligation, so this family of indicators shows how mature the infrastructure is.

**Common conformity rule** (used by scripts 6 to 9):

A data set (`dataset` or `series`) is **conformant** when it contains one `gmd:DQ_ConformanceResult` that meets **both** of these conditions:

- the specification title (`gmd:specification/gmd:CI_Citation/gmd:title`) contains `1089/2010`, either in the text or in the `xlink:href` of an anchor;
- the **same** result has `gmd:pass/gco:Boolean = true`. `1` is also accepted, and so is the lower-case `gco:boolean`.

Both conditions must belong to the same conformance result. A record that cites the regulation in one block and declares `pass=true` for another specification is **not** counted. This reproduces the historical SQL query of the official monitoring.

**Annex classification** (used by scripts 7 to 9):

The INSPIRE themes are grouped in three annexes. A data set is assigned to an annex when one of its keyword blocks contains:

- an anchor pointing to `http://inspire.ec.europa.eu/theme/<code>`, where the code belongs to that annex, **or**
- the theme name in any EU language (the multilingual lists are embedded in the scripts), inside a keyword block whose thesaurus title contains `GEMET - INSPIRE themes`.

A data set with themes from several annexes is counted in each of those annexes.

| Script | Indicator | Cell | Population (denominator) | Formula |
|--------|-----------|------|--------------------------|---------|
| `6_calculate_DSi2.py` | **DSi2** | B18 | All data sets (`dataset` + `series`) | conformant / data sets × 100 |
| `7_calculate_DSi2.1.py` | **DSi2.1** | B19 | Annex I data sets: reference data such as addresses, administrative units, cadastral parcels, coordinate reference systems, geographical grids, geographical names, hydrography, protected sites and transport networks (`ad au cp rs gg gn hy ps tn`) | conformant Annex I / Annex I × 100 |
| `8_calculate_DSi2.2.py` | **DSi2.2** | B20 | Annex II data sets: elevation, geology, land cover, orthoimagery (`el ge lc oi`) | conformant Annex II / Annex II × 100 |
| `9_calculate_DSi2.3.py` | **DSi2.3** | B21 | Annex III data sets: the 21 thematic themes such as buildings, land use, soil, natural risk zones, environmental monitoring facilities, species distribution, utilities, and so on (`af am ac br bu er ef hb hh lu mf mr nz of pd pf sr so sd su us`) | conformant Annex III / Annex III × 100 |

The results are rounded to the nearest integer. If the denominator is 0, the indicator is 0.

The annex split matters for business purposes. Annex I and II data are the reference layers that most other data sets depend on, and they had earlier legal deadlines. A low DSi2.1 is therefore usually a more serious gap than a low DSi2.3.

### NSi2.x – Accessibility through view and download services (`10_accessibility.py`)

The business question is: **can users actually see and get the data?** A data set that is well described but has no working service is useless in practice. This is the only step that calls external services, so its results reflect the real state of the infrastructure at the time of the run.

**How it works**

1. **Extraction.** The script parses every record in `metadata/` with `lxml`, but analyses **only data set records**: those whose resource type (`gmd:hierarchyLevel/gmd:MD_ScopeCode/@codeListValue`) is `dataset` or `series`, the same population counted by **DSi1.1**. Service records, other resource types, records without a scope code and `GetCapabilities.xml` are skipped, and the number of skipped records per type is printed. For each data set record it collects every `gmd:URL`, classified with these regular expressions (case-insensitive):
   - **view** URLs contain `WMS` or `WMTS`;
   - **download** URLs contain `WFS`, `atom`, `WCS`, `SOS`, `API Features` or `SensorThings`.

   A URL can be in both lists. The lists are saved to `view/View_metadata.csv` and `download/Download_metadata.csv`.
2. **Reachability check.** For each UUID the URLs are tried one after another, and the remaining ones are skipped as soon as one works.
   - **View**: `HEAD` with a 5 s timeout. If it does not return 200, the script falls back to `GET`. HTTP 200 counts as a success.
   - **Download**: `HEAD` with a 10 s timeout. The script falls back to `GET` only when `HEAD` returns 405 or 501. HTTP 200 counts as a success.

   The per-URL results are saved in `*_url_check_results.csv`, and the failures are saved in `*_failed_requests.log`.
3. **Aggregation.** The counts are written to `summary.csv` (valid view, valid download and valid both, per UUID). The percentages, rounded half-up, are written to the workbook:

| Indicator | Cell | Business meaning | Formula |
|-----------|------|------------------|---------|
| **NSi2.1** | B25 | Share of data sets with a view service link that is actually reachable | data set UUIDs with ≥ 1 reachable view URL / data set UUIDs with ≥ 1 view URL × 100 |
| **NSi2.2** | B26 | Share of data sets with a download service link that is actually reachable | data set UUIDs with ≥ 1 reachable download URL / data set UUIDs with ≥ 1 download URL × 100 |
| **NSi2** | B24 | Share of **all data sets** that are both viewable **and** downloadable | data set UUIDs reachable for view **and** download / all data set UUIDs (= DSi1.1 population) × 100 |

The denominator of NSi2 is every data set record, including those without any view or download URL. NSi2 is therefore normally much lower than NSi2.1 and NSi2.2. To analyse plain `dataset` records only, without `series`, remove `"series"` from `DATASET_SCOPE_CODES` in `10_accessibility.py`.

**Resume after an interruption**

Results are flushed to disk after every URL. If the run stops (Ctrl+C, crash, network outage), the next run reuses only the **successful** checks and checks the failed URLs again. A failure caused by the outage is therefore not stored as a permanent failure, and the final figures match those of an uninterrupted run. The `.accessibility_complete` marker tells the script whether the previous run finished. If it did, the next run starts from scratch. Use `--fresh` to force a full re-check:

```bash
python3 10_accessibility.py [--fresh] [metadata_dir] [summary.xlsx]
```

Two complete runs can still differ slightly, because server availability and response times change from one moment to another.

### NSi4.x – Conformity of network services

The business question is: **are the network services declared compliant with the network services rules?** Those rules are Commission Regulation (EC) **No 976/2009**. It sets the required operations, the performance (response time), the capacity and the availability (99 % of the time) of discovery, view, download and transformation services. A conformant service is one that users and applications can rely on.

**Common conformity rule** (scripts 13 to 17): this is the same "same `DQ_ConformanceResult`" logic as DSi2, but the specification title has to reference `976/2009`, either as text or as the ELI anchor `eli/reg/2009/976`.

**Service type**: the type is taken from a `LocalName` element whose `codeSpace` is the INSPIRE `SpatialDataServiceType` code list, or from the text of a `serviceType` element. Namespace prefixes are ignored.

| Script | Indicator | Cell | Population (denominator) |
|--------|-----------|------|--------------------------|
| `13_calculate_NSi4.py` | **NSi4** | B29 | All service records (`hierarchyLevel = service`) |
| `14_calculate_NSi4.1.py` | **NSi4.1** | B30 | Discovery services: catalogues that let users search the metadata |
| `15_calculate_NSi4.2.py` | **NSi4.2** | B31 | View services: display maps, e.g. WMS and WMTS |
| `16_calculate_NSi4.3.py` | **NSi4.3** | B32 | Download services: provide the data itself, e.g. WFS, Atom, WCS and OGC API Features |
| `17_calculate_NSi4.4.py` | **NSi4.4** | B33 | Transformation services: convert data, for example between coordinate systems |

Formula: conformant services of that type / services of that type × 100, rounded to the nearest integer. If there are no services of that type, the indicator is 0.

### `display_results.py` – terminal dashboard

This script reads `summary.xlsx` (first sheet) using only the standard library and prints:

- the endpoint (B1) and the harvest date (B2);
- the DSi1.x counts;
- every percentage indicator, grouped by the section titles found in column A, each with a text progress bar.

It stops at the `-----` separator row, so the "Additional information" block of the workbook is not shown. `MDi1.1` and `MDi1.2` (metadata conformity) are hidden, because this pipeline does not compute them yet. You can pass a different workbook as the first argument.

### `save_summary.py` – country copy of the results

The last step of the pipeline. It reads the country chosen in step 0 from `metadata/download_state.json` and copies `summary.xlsx` to `<COUNTRY>.xlsx`, for example `IT.xlsx` for Italy or `BE-GEO.xlsx`. The code is the first column of `countries_config.csv`.

- The worksheet inside the copy is renamed with the same code, so `IT.xlsx` contains a sheet called `IT`. Characters that Excel does not allow in sheet names are replaced with `_`, and the name is cut to 31 characters.
- `summary.xlsx` is **copied, not renamed**, and is never modified. It is the template every script writes into, so it has to stay in place for the next run.
- An existing `<COUNTRY>.xlsx` is overwritten with the new results.
- No copy is made when the metadata download is not complete, because the indicators would refer to part of the records only. A warning is printed instead.
- If the country file is open in Excel, the copy fails with a warning.

### `xlsx_summary.py` – workbook helper

This is a small library used by the other scripts, not a step of the pipeline. `update_cells(path, {"B7": 252, ...})` replaces the value of the given cells in the first worksheet. It edits the XML inside the `.xlsx` ZIP archive directly, so formatting and the other cells are left unchanged and no `openpyxl` is needed. The file is rewritten atomically through a temporary copy.

---

## Indicator → cell map (`summary.xlsx`, first sheet)

| Cell | Indicator | Type | Script |
|------|-----------|------|--------|
| B1 | Endpoint URL | text | 0 |
| B2 | Harvest date/time | text | 0 |
| B7 – B11 | DSi1.1 – DSi1.5 | count | 1 – 5 |
| B14 – B15 | MDi1.1 – MDi1.2 | % | *not computed* |
| B18 – B21 | DSi2, DSi2.1 – DSi2.3 | % | 6 – 9 |
| B24 – B26 | NSi2, NSi2.1, NSi2.2 | % | 10_accessibility |
| B29 – B33 | NSi4, NSi4.1 – NSi4.4 | % | 13 – 17 |

## Known limitations

- **Conformity is self-declared.** DSi2.x and NSi4.x measure what the metadata *declare* (`pass = true`). They do not test the data or the services against the regulations.
- **Rounding.** Scripts 6 to 17 use Python `round()`, which rounds halves to the nearest even number (12.5 → 12). `10_accessibility.py` rounds halves up (12.5 → 13). The difference only shows when a value falls exactly on .5.
- **DSi1.3, DSi1.4 and DSi1.5** count every record that carries the keyword, whatever its resource type.
- **Accessibility** depends on the moment of the run and on the network the script runs from. Firewalls, rate limits or temporary outages can lower NSi2.x.
- The NSi2.x URL classification relies on substrings of the URL (for example `wms` or `atom`). A URL that does not contain these markers is not recognised as a service link.
- The `summary.xlsx` writer expects the simple layout of the provided template. If the workbook is open in Excel during a run, the update fails with a warning, or with an error for the scripts that use `xlsx_summary.py`.
