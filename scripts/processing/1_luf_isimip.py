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
parser = argparse.ArgumentParser(description="ISIMIP3b LUF Pipeline")
parser.add_argument("--taxa", required=True)
parser.add_argument("--scenario", required=True)
parser.add_argument("--model", required=True)
parser.add_argument("--gcm", required=True)
parser.add_argument("--period", required=True)
parser.add_argument("--sdm_model", required=True)
parser.add_argument("--logfile", required=True)
parser.add_argument(
    "--mode",
    choices=["nat", "dhf", "both"],
    default="both",
    help="Output type: nat, dhf, or both"
)
args = parser.parse_args()


def log(msg):
    ts = datetime.datetime.now().strftime("[%Y-%m-%d %H:%M:%S]")
    with open(args.logfile, "a") as f:
        f.write(f"{ts} {msg}\n")
    print(msg)


# ============================================================
# 1. LAND USE FILE MAPPING
# ============================================================
LU_BASE_DIR = "/capacity/occr_davin/mguzman/P1/ISIMIP3b_LUF/30yr_means"


def find_lu_file(base_path, scenario, full_model_string):
    """
    Finds the specific LU file matching scenario.
    """
    search_dir = os.path.join(base_path, scenario)

    # 1. SPECIFIC LOGIC FOR OBSCLIM
    if scenario.lower() == "obsclim":
        target_file = "landuse_histsoc_mean_1981_2010.nc"
        potential_path = os.path.join(search_dir, target_file)
        if os.path.exists(potential_path):
            return potential_path
        log(
            f"Warning: Specific obsclim file {target_file} not found in {search_dir}")

    # 2. LOGIC FOR FUTURE SCENARIOS (adapt / noadapt)
    if "noadapt" in scenario.lower():
        provider = full_model_string.split("_")[0]
        target_model = f"{provider}-ssp".lower()
    else:
        target_model = full_model_string.lower().replace("_", "-")

    log(f"Searching for LU pattern: {target_model} in {search_dir}")

    for root, _, files in os.walk(search_dir):
        for file in files:
            file_lower = file.lower().replace("_", "-")
            if target_model in file_lower and file.endswith(".nc"):
                return os.path.join(root, file)
    return None


LU_FILE = None

if args.mode in ("dhf", "both"):
    LU_FILE = find_lu_file(
        LU_BASE_DIR,
        args.scenario,
        args.model
    )

    if not LU_FILE:
        raise FileNotFoundError(
            f"Could not locate LU file for {args.model} in {args.scenario}"
        )

    log(f"Matched LU File: {LU_FILE}")
else:
    log("NAT-only mode: land-use file lookup skipped.")

# ============================================================
# 2. PATHS & FILENAME SETUP
# ============================================================
BASE = "/capacity/occr_davin/mguzman/P1"
SDM_DIR = f"{BASE}/data/SDMs/isimip/isimip3/isimip3sdm"

WEIGHT_CSV = f"{BASE}/ISIMIP_dataset/LUF_git/data/Lumbierres_only_mean/{args.taxa}_ISIMIP_lumb.csv"
BRIDGE_PATH = f"{BASE}/ISIMIP_dataset/LUF_git/data/final_taxonomic_lookup_table.csv"

# Extract provider (e.g., 'magpie' from 'magpie_ssp' or 'magpie_gfdl-esm4')
lu_provider = args.model.split("_")[0].lower()
gcm_name = args.gcm.lower()

# Period and Scenario folders
start_yr = args.period.split("_")[0]
end_yr = args.period.split("_")[1]
scen_folder = args.scenario.split("soc")[0].lower()

if args.scenario == "obsclim":
    SDM_FILE = f"{SDM_DIR}/{args.taxa}/1981/obs/{args.sdm_model}/{args.sdm_model}_obs_{args.period}.nc"
else:
    SDM_FILE = (
        f"{SDM_DIR}/{args.taxa}/{start_yr}/{gcm_name}/{scen_folder}/{args.sdm_model}/"
        f"{args.sdm_model}_{gcm_name}_{scen_folder}_{args.period}.nc"
    )

log(f"Coupling LU ({lu_provider}) with SDM: {SDM_FILE}")

# ============================================================
# 3. FILENAME CONSTRUCTION & SKIP LOGIC
# ============================================================
bias_adj = "w5e5"
impact_model = f"sdm-{args.sdm_model}".lower()
clim_scen = scen_folder

# Define the target subdirectories
OUTDIR_NAT = f"{BASE}/ISIMIP_dataset/ISIMIP3/SDM_nat/{args.period}/{clim_scen}/{args.taxa}"
OUTDIR_DHF = f"{BASE}/ISIMIP_dataset/ISIMIP3/SDM_LU/{args.period}/{args.scenario}/{args.taxa}"
os.makedirs(OUTDIR_NAT, exist_ok=True)
os.makedirs(OUTDIR_DHF, exist_ok=True)

if args.scenario == "obsclim":
    filename_nat = f"sdm-{args.sdm_model.lower()}_obsclim_histsoc_nat_default_{args.taxa}pbuffer_global_30year-mean_{start_yr}_{end_yr}.nc"
    filename_dhf = f"sdm-{args.sdm_model.lower()}_obsclim_histsoc_default_{args.taxa}pbuffer_global_30year-mean_{start_yr}_{end_yr}.nc"
else:
    # Separate naming rule for clean natural files without land use tags
    filename_nat = (
        f"sdm-{args.sdm_model.lower()}_{gcm_name}_{bias_adj}_{clim_scen}_"
        f"nat_default_{args.taxa}pbuffer_global_30year-mean_{start_yr}_{end_yr}.nc"
    ).lower()

    filename_dhf = (
        f"sdm-{args.sdm_model.lower()}_{gcm_name}_{bias_adj}_{clim_scen}_"
        f"{args.scenario}+{lu_provider}_default_{args.taxa}pbuffer_global_30year-mean_{start_yr}_{end_yr}.nc"
    ).lower()

out_nat = os.path.join(OUTDIR_NAT, filename_nat)
out_dhf = os.path.join(OUTDIR_DHF, filename_dhf)

# Track execution intent flags
run_nat = args.mode in ("nat", "both")
run_dhf = args.mode in ("dhf", "both")


def evaluate_existing_files(f_nat, f_dhf):
    global run_nat, run_dhf

    if run_nat and os.path.exists(f_nat):
        try:
            with xr.open_dataset(f_nat) as ds:
                if f"{args.taxa}pbuffer" in ds.data_vars:
                    log(
                        f"INFO: Natural file {os.path.basename(f_nat)} "
                        "is valid. Skipping NAT generation."
                    )
                    run_nat = False
                else:
                    log(
                        f"WARNING: Expected variable "
                        f"{args.taxa}pbuffer not found in NAT file. "
                        "Removing file for rebuilding."
                    )
                    os.remove(f_nat)
        except Exception as e:
            log(
                f"WARNING: Natural file corrupt ({e}). "
                "Cleaning and marking for rebuild."
            )
            os.remove(f_nat)

    if run_dhf and os.path.exists(f_dhf):
        try:
            with xr.open_dataset(f_dhf) as ds:
                if f"{args.taxa}pbuffer" in ds.data_vars:
                    log(
                        f"INFO: Land-use file {os.path.basename(f_dhf)} "
                        "is valid. Skipping LU generation."
                    )
                    run_dhf = False
                else:
                    log(
                        f"WARNING: Expected variable "
                        f"{args.taxa}pbuffer not found in LU file. "
                        "Removing file for rebuilding."
                    )
                    os.remove(f_dhf)
        except Exception as e:
            log(
                f"WARNING: Land-use file corrupt ({e}). "
                "Cleaning and marking for rebuild."
            )
            os.remove(f_dhf)


evaluate_existing_files(out_nat, out_dhf)

# Exit pipeline early if neither directory requires new processing arrays
if not run_nat and not run_dhf:
    log("SKIP: Both destination files already exist and are valid. Halting script execution.")
    exit(0)

# ============================================================
# 4. PROCESSING PIPELINE
# ============================================================
log("Loading SDM and aligning species...")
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

taxaprob_sdm = sdm_prob

if run_dhf:
    log("Applying Land Use Filter...")
    lu_raw = xr.open_dataset(LU_FILE, chunks={"lat": 360, "lon": 720})
    W_clean = W_df.loc[common_species].drop(
        columns=['sis_taxon_id', 'species', 'species_clean', 'species_sdm'], errors='ignore')

    valid_cols = [col for col in W_clean.columns if col in lu_raw]
    if not valid_cols:
        valid_cols = [
            col for col in W_clean.columns if f"{col}_{args.period}" in lu_raw]
        lu_da = lu_raw[[f"{c}_{args.period}" for c in valid_cols]].to_array(
            dim="isimip_layer").astype("float32")
    else:
        lu_da = lu_raw[valid_cols].to_array(
            dim="isimip_layer").astype("float32")

    lu_da = lu_da.assign_coords(isimip_layer=valid_cols)
    W_da_local = xr.DataArray(W_clean[valid_cols].values.astype(
        "float32"), dims=["species", "isimip_layer"]).compute()

    LUF_map = (lu_da * W_da_local).sum(dim="isimip_layer")
    taxaprob_luf = sdm_prob * LUF_map

# ============================================================
# 5. FINAL ASSEMBLY & SAVING
# ============================================================
ISIMIP_FILL = np.float32(1.e+20)
ref_date = "1601-01-01 00:00:00"

time_val = cftime.date2num(
    pd.to_datetime(f"{start_yr}-01-01"),
    units=f"days since {ref_date}",
    calendar="proleptic_gregorian"
)

var_name = f"{args.taxa}pbuffer"

var_attrs = {
    "standard_name": var_name,
    "long_name": f"{args.taxa} Probability Buffer",
    "units": "1",
    "valid_range": np.array([0.0, 1.0], dtype="float32"),
    "_FillValue": ISIMIP_FILL,
    "missing_value": ISIMIP_FILL,
    "comments": f"{args.taxa} probability masked by {args.taxa} Buffer."
}


def create_ds(da, is_luf=False):
    da.attrs = var_attrs.copy()
    if is_luf:
        da.attrs["description"] = f"Land-use filtered {args.taxa} Probability Buffer"
    else:
        da.attrs["description"] = f"Raw un-filtered {args.taxa} Probability Buffer"

    ds = xr.Dataset({var_name: da.expand_dims(time=[time_val])})

    for coord in ['lat', 'lon']:
        ds[coord] = ds[coord].astype('float32')

    ds['time'].attrs = {
        "standard_name": "time",
        "long_name": "Time",
        "units": f"days since {ref_date}",
        "calendar": "proleptic_gregorian",
        "axis": "T"
    }

    ds.attrs = {
        "title": f"Terrestrial Biodiversity - {args.taxa.capitalize()}",
        "species_format": "Genus_species",
        "time-step": "30-year mean",
        "period": args.period,
        "institution": "Wyss Academy for Nature, University of Bern",
        "contact": "Mirely Guzman Torres, mirely.guzmantorres@unibe.ch",
        "isimip_round": "ISIMIP3",
        "source": f"Land use and irrigation data from ISIMIP3, 30-year mean" if is_luf else "SDM without direct human influence (nat)",
        "history": f"Created {datetime.datetime.now().strftime('%Y-%m-%d')}",
        "comment": "Data prepared for ISIMIP3 submission"
    }
    return ds


encoding = {
    var_name: {"zlib": True, "complevel": 5, "chunksizes": (1, 100, 360, 720)},
    "time": {"dtype": "double", "_FillValue": None},
    "lat": {"_FillValue": None},
    "lon": {"_FillValue": None}
}

# Thread-safe context block execution
with dask.config.set(scheduler='threads'):
    with ProgressBar():
        if run_nat:
            log(f"Exporting Clean NAT target to: {out_nat}")
            ds_nat = create_ds(taxaprob_sdm, is_luf=False)
            ds_nat.to_netcdf(out_nat, encoding=encoding,
                             format="NETCDF4_CLASSIC")
            del ds_nat

        if run_dhf:
            log(f"Exporting Land-Use Filtered target to: {out_dhf}")
            ds_dhf = create_ds(taxaprob_luf, is_luf=True)
            ds_dhf.to_netcdf(out_dhf, encoding=encoding,
                             format="NETCDF4_CLASSIC")
            del ds_dhf

# Clean memory structures
if 'taxaprob_luf' in locals():
    del taxaprob_luf
if 'LUF_map' in locals():
    del LUF_map
del taxaprob_sdm
gc.collect()

log("SUCCESS: Process Complete.")
