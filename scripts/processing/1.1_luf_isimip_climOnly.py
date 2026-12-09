import dask
import gc
import os
import argparse
import pandas as pd
import numpy as np
import xarray as xr
import datetime
import cftime
from dask.diagnostics import ProgressBar

# ============================================================
# ARGUMENT PARSER
# ============================================================
parser = argparse.ArgumentParser(
    description="Climate-Only ISIMIP3b LUF Pipeline")
parser.add_argument("--taxa", required=True)
parser.add_argument("--scenario", required=True)  # e.g., ssp126
parser.add_argument("--gcm", required=True)
parser.add_argument("--period", required=True)
parser.add_argument("--sdm_model", required=True)
parser.add_argument("--logfile", required=True)
args = parser.parse_args()


def log(msg):
    ts = datetime.datetime.now().strftime("[%Y-%m-%d %H:%M:%S]")
    with open(args.logfile, "a") as f:
        f.write(f"{ts} {msg}\n")
    print(msg)


# ============================================================
# 1. FIXED PARAMETERS & LAND USE MAPPING
# ============================================================
# Land-use reference point is the 30 years mean from 1981 to 2010, samed as for the SDMs
BASELINE_PER = "1981_2010"
BASE = "/capacity/occr_davin/mguzman/P1"
LU_BASE_DIR = f"{BASE}/ISIMIP3b_LUF/30yr_means"


def find_historical_lu_file():
    """Returns the obsclim land-use file to isolate climate signal."""
    search_dir = os.path.join(LU_BASE_DIR, "obsclim")
    target_file = f"landuse_histsoc_mean_{BASELINE_PER}.nc"
    potential_path = os.path.join(search_dir, target_file)
    if os.path.exists(potential_path):
        return potential_path
    raise FileNotFoundError(f"Missing historical LU file: {potential_path}")


LU_FILE = find_historical_lu_file()
log(f"CLIMATE-ONLY MODE: Using Fixed Historical LU (1981-2010): {LU_FILE}")

# ============================================================
# 2. PATHS & FILENAME SETUP
# ============================================================
SDM_DIR = f"{BASE}/SDM/isimip/isimip3/isimip3sdm"
OUTDIR = f"{BASE}/Approach3_esacci/New_LUF_hybrid_mean/Suit_ClimOnly/{args.period}/{args.scenario}/{args.taxa}"
os.makedirs(OUTDIR, exist_ok=True)

WEIGHT_CSV = f"{BASE}/Approach3_esacci/data/Aff_suit_mean/{args.taxa}_ISIMIP_hybrid.csv"
BRIDGE_PATH = f"{BASE}/data/taxonomy/final_taxonomic_lookup_table.csv"

gcm_name = args.gcm.lower()
start_yr = args.period.split("_")[0]
end_yr = args.period.split("_")[1]

# SDM paths only use the core SSP (e.g., ssp126), not soc-adapt/noadapt
sdm_scen = args.scenario[:6]

SDM_FILE = (
    f"{SDM_DIR}/{args.taxa}/{start_yr}/{gcm_name}/{sdm_scen}/{args.sdm_model}/"
    f"{args.sdm_model}_{gcm_name}_{sdm_scen}_{args.period}.nc"
)

# Output filename uses 'histsoc' and 'clim-only' for tracking
filename = (
    f"sdm-{args.sdm_model.lower()}_{gcm_name}_w5e5_{sdm_scen}_"
    f"histsoc_clim-only_{args.taxa}prob_global_30year-mean_"
    f"{start_yr}_{end_yr}.nc"
).lower()

outfile = os.path.join(OUTDIR, filename)

if os.path.exists(outfile):
    try:
        with xr.open_dataset(outfile) as check:
            log(f"SKIP: {outfile} already exists and is valid.")
            exit(0)
    except:
        log(f"REPLACE: {outfile} is corrupted. Re-running...")
        os.remove(outfile)

# ============================================================
# 3. COMPUTATION
# ============================================================
log(f"Loading SDM: {SDM_FILE}")
sdm_ds = xr.open_dataset(SDM_FILE, chunks={
                         "species": 100, "latitude": 360, "longitude": 720}, decode_times=False)
raw_names = sdm_ds.species_name.load().values
name_to_index = {(n.decode().strip().replace(" ", "_") if isinstance(
    n, bytes) else str(n).strip().replace(" ", "_")): i for i, n in enumerate(raw_names)}

W_df = pd.read_csv(WEIGHT_CSV)
bridge = pd.read_csv(BRIDGE_PATH)
name_map = dict(
    zip(bridge['IUCN_Name'].str.replace(" ", "_"), bridge['SDM_Name']))
W_df['species_sdm'] = W_df['species'].str.replace(" ", "_").map(
    name_map).fillna(W_df['species'].str.replace(" ", "_"))
W_df = W_df.set_index('species_sdm')

common_species = [sp for sp in W_df.index if sp in name_to_index]
indices = [name_to_index[sp] for sp in common_species]

sdm_prob = sdm_ds["p_buffer"].isel(time=0, species=indices).astype("float32")
sdm_prob = sdm_prob.assign_coords(species=("species", common_species)).rename({
    "latitude": "lat", "longitude": "lon"})

log(f"Applying Historical Land Use Filter ({BASELINE_PER})...")
lu_raw = xr.open_dataset(LU_FILE, chunks={"lat": 360, "lon": 720})
W_clean = W_df.loc[common_species].drop(
    columns=['sis_taxon_id', 'species', 'species_clean', 'species_sdm'], errors='ignore')

# Force mapping to 1981_2010 columns
valid_cols = [
    col for col in W_clean.columns if f"{col}_{BASELINE_PER}" in lu_raw]
lu_da = lu_raw[[f"{c}_{BASELINE_PER}" for c in valid_cols]
               ].to_array(dim="isimip_layer").astype("float32")
lu_da = lu_da.assign_coords(isimip_layer=valid_cols)
W_da_local = xr.DataArray(W_clean[valid_cols].values.astype(
    "float32"), dims=["species", "isimip_layer"]).compute()

LUF_map = (lu_da * W_da_local).sum(dim="isimip_layer")
taxaprob_luf = sdm_prob * LUF_map
taxaprob_sdm = sdm_prob

# ============================================================
# 4. METADATA ASSEMBLY
# ============================================================
ISIMIP_FILL = np.float32(1.e+20)
ref_date = "1601-01-01 00:00:00"
time_val = cftime.date2num(pd.to_datetime(
    f"{start_yr}-01-01"), units=f"days since {ref_date}", calendar="proleptic_gregorian")

var_luf = f"{args.taxa}prob-luf"

taxaprob_luf.attrs = {
    "standard_name": var_luf,
    "long_name": f"Climate-only Terrestrial {args.taxa} Species Probability of Occurrence",
    "units": "Probability of occurrence",
    "_FillValue": ISIMIP_FILL,
    "description": f"SDM results for {sdm_scen} climate coupled with fixed historical 1981-2010 land use."
}

ds_output = xr.Dataset({
    var_luf: taxaprob_luf.expand_dims(time=[time_val])
})

for coord in ['lat', 'lon', 'time']:
    ds_output[coord] = ds_output[coord].astype('float32')

ds_output.attrs = {
    "title": "Climate-only Terrestrial Biodiversity Counterfactual",
    "isimip_round": "ISIMIP3b",
    "source": f"Future Climate: {args.gcm} {sdm_scen}; Land-Use: Historical Baseline ({BASELINE_PER})",
    "comment": "Used to isolate climate impacts by freezing land use at historical baseline (1981-2010)."
}

# ============================================================
# 5. WRITE OUTPUT
# ============================================================
encoding = {
    var_luf: {"zlib": True, "complevel": 5, "chunksizes": (1, 100, 360, 720)},
    "time": {"dtype": "double", "_FillValue": None}
}

log(f"Exporting Clim-Only file: {outfile}")
with dask.config.set(scheduler='threads'):
    with ProgressBar():
        ds_output.to_netcdf(outfile, encoding=encoding,
                            format="NETCDF4_CLASSIC")

log("SUCCESS: Climate-Only Process Complete.")
