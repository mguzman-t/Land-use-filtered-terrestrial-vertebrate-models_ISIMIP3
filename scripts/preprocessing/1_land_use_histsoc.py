import os
import xarray as xr
import numpy as np
import argparse

# -----------------------------
# ARGUMENT PARSING
# -----------------------------
parser = argparse.ArgumentParser(
    description='Process ISIMIP3a Historical Landuse means.')
parser.add_argument('--input', type=str, required=True,
                    help='Path to histsoc input folder containing ISIMIP3a landuse netCDF files')
parser.add_argument('--output', type=str, required=True,
                    help='Path to save results')
parser.add_argument('--label', type=str, required=True,
                    help='Scenario label (e.g., histsoc)')
args = parser.parse_args()

os.makedirs(args.output, exist_ok=True)

# -----------------------------
# CONFIGURATION
# -----------------------------
# Target baseline historical period
periods = [(1981, 2010)]

forest_vars = ["primary_forests", "primary_nonforests",
               "secondary_forests", "secondary_nonforests"]
totals_vars = ["pastures", "cropland_rainfed", "cropland_irrigated"]
urban_vars = ["urbanareas"]

# -----------------------------
# HELPER FUNCTION
# -----------------------------


def compute_period_mean(ds, start_year, end_year):
    # Dynamic normalization: subtract the initial time value so the series always starts at 0, then add 1901
    time_values = ds["time"].values
    years = 1901 + (time_values - time_values[0])
    ds = ds.assign_coords(year=("time", years))

    # Slice the dataset tracking the mapped year coordinate values
    ds_period = ds.where((ds.year >= start_year) &
                         (ds.year <= end_year), drop=True)

    # Print verification to ensure the subsetted time dimension contains exactly 30 years
    time_length = len(ds_period.time)
    print(
        f"Verifying temporal slice: Found {time_length} steps for the period {start_year}-{end_year}")

    if time_length == 0:
        print(f"Error: No data steps found for {start_year}-{end_year}")
        return None
    elif time_length != (end_year - start_year + 1):
        print(
            f"Warning: Expected {end_year - start_year + 1} years, but found {time_length} steps instead.")

    # Calculate the multi-decadal mean across the filtered timeframe while retaining spatial masks
    return ds_period.mean(dim="time", skipna=True)


# -----------------------------
# PROCESS HISTORICAL DATA
# -----------------------------
print(f"Processing Historical Scenario: {args.label}")

all_files = [f for f in os.listdir(args.input) if f.endswith(".nc")]

if not all_files:
    print(f" No NetCDF files found in {args.input}")
    exit()

period_datasets = {f"{start}_{end}": [] for start, end in periods}

for file in all_files:
    path = os.path.join(args.input, file)

    # decode_times=False is used because time variables are numeric float indexes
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

        print(f"  Extracting matching variables from file: {file}")
        for start, end in periods:
            ds_mean = compute_period_mean(ds[selected_vars].load(), start, end)
            if ds_mean is not None:
                period_datasets[f"{start}_{end}"].append(ds_mean)

# Combine the individual structural arrays into a single dataset
final_data_vars = {}
for p_key, ds_list in period_datasets.items():
    if ds_list:
        try:
            merged = xr.merge(ds_list, compat='override')
            for v in merged.data_vars:
                final_data_vars[f"{v}_{p_key}"] = merged[v]
        except Exception as e:
            print(f" Merge error for historical period {p_key}: {e}")

if final_data_vars:
    combined_ds = xr.Dataset(final_data_vars)
    out_filename = f"landuse_{args.label}_mean_{periods[0][0]}_{periods[0][1]}.nc"
    combined_ds.to_netcdf(os.path.join(args.output, out_filename))
    print(f" Saved unified historical dataset: {out_filename}")
