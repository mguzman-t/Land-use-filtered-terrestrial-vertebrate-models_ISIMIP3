import os
import xarray as xr
import numpy as np
import argparse


# -----------------------------
# ARGUMENT PARSING
# -----------------------------
parser = argparse.ArgumentParser(description='Process ISIMIP3b Landuse means.')
parser.add_argument('--input', type=str, required=True,
                    help='Path to scenario input folder')
parser.add_argument('--output', type=str, required=True,
                    help='Path to save results')
parser.add_argument('--label', type=str, required=True, help='Scenario label')
args = parser.parse_args()

os.makedirs(args.output, exist_ok=True)

# -----------------------------
# CONFIGURATION
# -----------------------------
periods = [(2041, 2070), (2071, 2100)]

groups = [
    "image_gfdl-esm4", "image_ipsl-cm6a-lr", "image_mpi-esm1-2-hr", "image_mri-esm2-0", "image_ukesm1-0-ll",
    "magpie_gfdl-esm4", "magpie_ipsl-cm6a-lr", "magpie_mpi-esm1-2-hr", "magpie_mri-esm2-0", "magpie_ukesm1-0-ll",
    "image_ssp", "magpie_ssp"
]

forest_vars = ["primary_forests", "primary_nonforests",
               "secondary_forests", "secondary_nonforests"]
totals_vars = ["pastures", "cropland_rainfed", "cropland_irrigated"]
urban_vars = ["urbanareas"]

# -----------------------------
# HELPER FUNCTION
# -----------------------------


def compute_period_mean(ds, start_year, end_year):
    years = 2015 + ds["time"].values
    ds = ds.assign_coords(year=("time", years))

    # Slicing with drop=True ensures we don't carry empty coordinates
    ds_period = ds.where((ds.year >= start_year) &
                         (ds.year <= end_year), drop=True)

    if len(ds_period.time) == 0:
        return None

    # skipna=True is critical to prevent entire pixels from becoming NaN due to ocean masking
    return ds_period.mean(dim="time", skipna=True)


# -----------------------------
# PROCESS EACH GROUP
# -----------------------------
print(f"🚀 Processing Scenario: {args.label}")

for group in groups:
    group_files = [f for f in os.listdir(
        args.input) if group in f and f.endswith(".nc")]

    if not group_files:
        continue

    print(f"  🔍 Group: {group} (Found {len(group_files)} files)")
    period_datasets = {f"{start}_{end}": [] for start, end in periods}

    for file in group_files:
        path = os.path.join(args.input, file)

        # Using 'with' ensures the file is closed immediately after reading
        with xr.open_dataset(path, decode_times=False) as ds:
            selected_vars = []
            if "landuse-forests" in file:
                selected_vars = [v for v in ds.data_vars if v in forest_vars]
            elif "landuse-totals" in file:
                selected_vars = [v for v in ds.data_vars if v in totals_vars]
            elif "landuse-urbanareas" in file:
                selected_vars = [v for v in ds.data_vars if v in urban_vars]

            if not selected_vars:
                continue

            for start, end in periods:
                ds_mean = compute_period_mean(
                    ds[selected_vars].load(), start, end)
                if ds_mean is not None:
                    period_datasets[f"{start}_{end}"].append(ds_mean)

    # Combine periods into one file
    final_data_vars = {}
    for p_key, ds_list in period_datasets.items():
        if ds_list:
            try:
                # compat='override' ignores minor lat/lon rounding differences
                merged = xr.merge(ds_list, compat='override')
                for v in merged.data_vars:
                    final_data_vars[f"{v}_{p_key}"] = merged[v]
            except Exception as e:
                print(f"      ❌ Merge error in {group} for {p_key}: {e}")

    if final_data_vars:
        combined_ds = xr.Dataset(final_data_vars)
        clean_group = group.rstrip('_-')
        out_filename = f"{args.label}_30y_means_{clean_group}.nc"
        combined_ds.to_netcdf(os.path.join(args.output, out_filename))
        print(f"    ✅ Saved {out_filename}")
