<img width="2909" height="2268" alt="image" src="https://github.com/user-attachments/assets/37106bca-e851-400d-9afe-5b76f6ad35fe" /># Land-use filtering for ISIMIP3 terrestrial vertebrate species distribution models

This repository contains the scripts and supporting reference tables used to apply species-specific land-use filters to climate-based terrestrial vertebrate species distribution model (SDM) outputs for ISIMIP3. It documents the land-use component of the model framework described in the manuscript *ISIMIP3sdm v.1.0.0: Biodiversity models for the third round of the Inter-Sectoral Impact Model Intercomparison Project Phase 3* (Karger, Guzman-Torres, Davin and Zurell; EGUsphere manuscript **egusphere-2026-7824**, submitted to *Geoscientific Model Development*).

This repository provides the preprocessing and processing scripts used to generate the climate-only and land-use-filtered terrestrial vertebrate SDM outputs for ISIMIP3. The workflow processes existing climate-based SDM predictions, derives species-specific habitat suitability weights, incorporates land-use information, and exports the resulting datasets in the ISIMIP format.

## Method

The workflow derives species-specific compatibility weights for eight ISIMIP land-use categories from IUCN habitat preferences, an ESA-CCI/IUCN habitat association crosswalk (Lumbierres et al., 2022), and an ESA-CCI-to-ISIMIP land-use correspondence table. It then combines these weights with grid-cell land-use fractions and multiplies the resulting land-use suitability score by the climate-based SDM score:

$$
L_{s,g} = \sum_{k=1}^{8} w_{s,k} f_{k,g}
$$

$$
q^{CL}_{s,g} = q^{C}_{s,g} \times L_{s,g}
$$

where:
- $L_{s,g}$ is the land-use suitability score for species $s$ in grid cell $g$.
- $w_{s,k}$ is the species-specific habitat suitability weight for land-use class $k$.
- $f_{k,g}$ is the fractional cover of land-use class $k$ in grid cell $g$.
- $q^{C}_{s,g}$ is the climate-based SDM suitability score (0-1).
- $q^{CL}_{s,g}$ is the resulting land-use-filtered suitability score.

The resulting $q^{CL}_{s,g}$ is interpreted as a habitat-weighted suitability score rather than an independently calibrated probability of occupancy. 

The land-use filter is applied after SDM fitting; the SDMs are not refitted.

The eight land-use classes are primary forests, secondary forests, primary non-forests, secondary non-forests, rainfed cropland, irrigated cropland, pastures and urban areas.

## Repository structure

```text
.
├── data/
│   ├── habitats_med_high/             # IUCN habitat inputs and crosswalk reference tables
│   ├── Lumbierres_only_mean/          # Species-by-land-use weights used by the processing script
│   └── final_taxonomic_lookup_table.csv # IUCN-to-SDM species-name correspondence
└── scripts/
    ├── preprocessing/
    │   ├── crosswalk.R                # Construct species-specific habitat weights
    │   ├── 1_land_use_histsoc.py      # Historical 1981–2010 land-use means
    │   └── 1_land_use.py              # Future 2041–2070 and 2071–2100 means
    ├── processing/
    │   └── 1_luf_isimip.py            # Apply land-use weights to SDM NetCDF outputs
    └── jobs_bash/                     # Batch execution scripts for the computing environment
```

The listing highlights the main components rather than every file. Consult `data/` and `scripts/jobs_bash/` for the included inputs and execution scripts.

## Workflow

### 1. Derive habitat compatibility weights

Run `scripts/preprocessing/crosswalk.R` with R and the `dplyr` and `tidyr` packages. It reads the habitat master tables and crosswalk files under `data/habitats_med_high/`, excludes records flagged as possibly extinct, and links IUCN habitat codes to ESA-CCI and ISIMIP land-use categories. Suitable habitats receive a score of 1 and marginal habitats 0. Positive crosswalk associations are normalised within ESA-CCI classes to weights between 0.5 and 1 before aggregation.

The script writes two alternative weight sets: `data/Lumbierres_only_mean/` and `data/Full_affinity_mean/`. **The supplied filtering script uses `Lumbierres_only_mean`, not `Full_affinity_mean`.** The latter is an alternative incorporating additional taxon-level affinity factors, but those values are for current land-use so we considered they are not appropiate to model future species-distributions.

### 2. Calculate 30-year land-use means

- `scripts/preprocessing/1_land_use_histsoc.py` selects historical land-use variables and averages the **1981–2010** period.
- `scripts/preprocessing/1_land_use.py` processes future land-use files and calculates means for **2041–2070** and **2071–2100**. It groups files by land-use model and climate-forcing identifiers.

Both scripts accept `--input`, `--output` and `--label` arguments and read NetCDF data using `xarray`. The input NetCDF files must contain the land-use variables expected by the scripts, including the forest, non-forest, cropland, pasture and urban fractions. The scripts use assumptions about the numeric time coordinate (historical years indexed from 1901; future years indexed from 2015); verify these conventions against the downloaded ISIMIP files before running on other datasets.

Example command structure (replace placeholders with actual directories and labels):

```bash
python scripts/preprocessing/1_land_use_histsoc.py --input /path/to/historical/netcdf --output /path/to/30yr_means/obsclim --label histsoc
python scripts/preprocessing/1_land_use.py --input /path/to/future/netcdf --output /path/to/30yr_means/SCENARIO --label SCENARIO
```

### 3. Apply the land-use filter

`scripts/processing/1_luf_isimip.py` reads an existing SDM NetCDF file (`p_buffer`), matches species to the weight table using `data/final_taxonomic_lookup_table.csv`, and calculates a land-use score by summing the products of matching land-use fractions and species weights. It multiplies the score by the buffered SDM output, then writes NetCDF files for the selected mode:

- `nat`: export the unfiltered buffered climate-based score;
- `dhf`: export the land-use-filtered score;
- `both`: export both.

The script requires `--taxa`, `--scenario`, `--model`, `--gcm`, `--period`, `--sdm_model` and `--logfile`, with optional `--mode` (default `both`). The accepted values must correspond to the naming conventions of the input SDM and land-use files. Historical (`obsclim`) and future file paths are constructed differently.

Example command structure:

```bash
python scripts/processing/1_luf_isimip.py \
  --taxa TAXON --scenario SCENARIO --model LAND_USE_MODEL \
  --gcm GCM --period START_END --sdm_model SDM_ALGORITHM \
  --logfile /path/to/run.log --mode both
```

**Environment-specific configuration:** The processing script currently contains absolute paths under `/capacity/occr_davin/mguzman/P1/` for SDM inputs, 30-year land-use means, weights and output directories. These paths must exist or be adapted before execution outside our original UBELIX environment. The processed climate-based SDM NetCDF inputs and full ISIMIP land-use time series are external dependencies, available at the ISIMIP3 repository.

The included `scripts/jobs_bash/` directory contains the batch execution scripts used to organise runs. Consult those files for the actual scenario combinations and submission commands.

## Outputs and interpretation

The processing script writes compressed NetCDF4-classic files with a taxon-specific buffered suitability variable (for example, `birdpbuffer`), species coordinates, latitude, longitude and a time coordinate. It organises unfiltered outputs under `SDM_nat/` and filtered outputs under `SDM_LU/` in the configured ISIMIP directory. Existing output files containing the expected taxon variable may be skipped.

The filtered score reflects the combined effects of the supplied climate-based SDM score and the fraction of land-use categories considered compatible with each species. It should not be interpreted as an independently validated estimate of occupancy, abundance or population persistence.

## Software requirements

- **R:** `dplyr`, `tidyr` (for `crosswalk.R`).
- **Python:** `numpy`, `pandas`, `xarray`, `dask`, `cftime`, plus a NetCDF-compatible backend for writing NetCDF4 files.
- A computing environment with sufficient memory and storage for species-by-grid NetCDF arrays. The workflow was developed for UBELIX HPC.

## Data provenance and limitations

The habitat weights depend on the version and interpretation of the IUCN habitat classifications, the Lumbierres et al. habitat associations, and the ESA-CCI-to-ISIMIP correspondence tables (from Table 1, Chen et al., 2022, https://doi.org/10.1038/s41597-022-01208-6). The script uses suitable habitats and excludes marginal habitats in the default weights. Species-name harmonisation relies on the supplied lookup table. The filter operates on the buffered SDM output and is limited by its spatial mask and underlying model assumptions.

The repository provides the land-use post-processing implementation and supporting reference material. Reproducing the full ISIMIP3sdm modelling chain additionally requires the climate-based SDM code, original inputs and run configurations described in the associated manuscript.

## Manuscript and citation

**Associated manuscript:** Karger, D. N., Guzman-Torres, M., Davin, E. L., and Zurell, D. *ISIMIP3sdm v.1.0.0: Biodiversity models for the third round of the Inter-Sectoral Impact Model Intercomparison Project Phase 3*. Submitted to *Geoscientific Model Development*.

The software licence is specified in the repository's `LICENSE` file.
