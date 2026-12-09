import os
import xarray as xr

# --- CONFIG ---
input_dir = "/capacity/occr_davin/mguzman/P1/data/ISIMIP3b/histsoc"
output_dir = "/capacity/occr_davin/mguzman/P1/ISIMIP3b_LUF/LU_30y/obs"
os.makedirs(output_dir, exist_ok=True)

start_p, end_p = 1981, 2010

forest_vars = ["primary_forests", "primary_nonforests",
               "secondary_forests", "secondary_nonforests"]
totals_vars = ["pastures", "cropland_rainfed", "cropland_irrigated"]
urban_vars = ["urbanareas"]


def compute_hist_mean(ds, start_year, end_year):
    # Get the raw time values from the file (like 189, 190...)
    raw_times = ds["time"].values

    # Calculate the shift needed to make the first year 1850
    # If raw_times[0] is 189, shift is 1850 - 189 = 1661
    shift = 1850 - raw_times[0]
    actual_years = raw_times + shift

    print(
        f"   Time Debug: File starts at {raw_times[0]}. Adjusted start: {actual_years[0]}")

    ds = ds.assign_coords(year=("time", actual_years))

    # Now slice for 1981-2010
    ds_period = ds.sel(time=(actual_years >= start_year)
                       & (actual_years <= end_year))

    if ds_period.sizes['time'] == 0:
        print(
            f"   Still could not find {start_year}-{end_year}. Available: {actual_years[0]}-{actual_years[-1]}")
        return None

    return ds_period.mean(dim="time", skipna=True)


# --- PROCESS ---
all_files = [f for f in os.listdir(input_dir) if f.endswith(".nc")]
hist_datasets = []

print(f" Processing Historical Period: {start_p}-{end_p}")

for file in all_files:
    path = os.path.join(input_dir, file)

    # variables
    if "landuse-forests-and-natural-vegetation" in file:
        vars_to_check = forest_vars
    elif "landuse-totals" in file:
        vars_to_check = totals_vars
    elif "landuse-urbanareas" in file:
        vars_to_check = urban_vars
    else:
        continue

    with xr.open_dataset(path, decode_times=False) as ds:
        actual_vars = [v for v in ds.data_vars if v in vars_to_check]

        if not actual_vars:
            print(
                f" File found ({file}) but variables {vars_to_check} not found inside.")
            continue

        ds_mean = compute_hist_mean(ds[actual_vars].load(), start_p, end_p)

        if ds_mean is not None:
            print(
                f"  Processed {file} (Found {ds_mean.sizes.get('time', 'mean')} data)")
            for var in ds_mean.data_vars:
                ds_mean = ds_mean.rename({var: f"{var}_{start_p}_{end_p}"})
            hist_datasets.append(ds_mean)
        else:
            print(f" Failed to find years {start_p}-{end_p} in {file}")

# --- MERGE ---
if hist_datasets:
    combined_hist = xr.merge(hist_datasets, compat='override')
    out_file = os.path.join(
        output_dir, f"landuse_histsoc_mean_{start_p}_{end_p}.nc")
    combined_hist.to_netcdf(out_file)
    print(f"\n Saved to: {out_file}")
