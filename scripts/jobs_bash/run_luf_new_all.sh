#!/bin/bash

# ============================================================
# ISIMIP3b LUF PIPELINE - GLOBAL EXECUTION SCRIPT
# ============================================================

# Paths
BASE="/capacity/occr_davin/mguzman/P1"
LU_DIR="$BASE/ISIMIP3b_LUF/30yr_means"
PYTHON_SCRIPT="/capacity/occr_davin/mguzman/P1/Approach3_esacci/scripts/1_luf_isimip.py"

# Dimensions
TAXA=("bird" "amphibian" "mammal" "reptile")
SDMMODELS=("gam" "glm" "randomForest")
PERIODS=("2041_2070")
GCM_LIST=("gfdl-esm4" "ipsl-cm6a-lr" "mpi-esm1-2-hr" "mri-esm2-0" "ukesm1-0-ll")
PROVIDERS=("image" "magpie")

# Scenarios covering both adapt and noadapt land use
SCENARIOS=(
    "ssp126soc-adapt" "ssp370soc-adapt" "ssp585soc-adapt"
    "ssp126soc-noadapt" "ssp370soc-noadapt" "ssp585soc-noadapt"
) 

# Parallel Processing Control
MAX_JOBS=2
current_jobs=0

# ============================================================
# EXECUTION LOOPS
# ============================================================

for period in "${PERIODS[@]}"; do
    for scenario in "${SCENARIOS[@]}"; do
        for gcm in "${GCM_LIST[@]}"; do
            for provider in "${PROVIDERS[@]}"; do
                
                # PROTOCOL LOGIC:
                # noadapt uses the 'ssp' file and passes 'provider_ssp' to Python.
                # adapt uses the GCM-specific file and passes 'provider_gcm'.
                if [[ "$scenario" == *"noadapt"* ]]; then
                    LU_FILENAME="${scenario}_30y_means_${provider}_ssp.nc"
                    MODEL_ARG="${provider}_ssp"
                else
                    LU_FILENAME="${scenario}_30y_means_${provider}_${gcm}.nc"
                    MODEL_ARG="${provider}_${gcm}"
                fi
                
                LU_PATH="$LU_DIR/$scenario/$LU_FILENAME"
                
                # Check if the required Land Use file exists
                if [ ! -f "$LU_PATH" ]; then
                    echo "MISSING LU FILE: $LU_PATH (Skipping...)"
                    continue
                fi

                for sdm in "${SDMMODELS[@]}"; do
                    # Force the sdm name to lowercase for the filename check (randomForest -> randomforest)
                    SDM_LOWER=$(echo "$sdm" | tr '[:upper:]' '[:lower:]')
                    
                    for taxa in "${TAXA[@]}"; do
                        
                        # Time variables for filename
                        START_YR=$(echo "$period" | cut -d'_' -f1)
                        END_YR=$(echo "$period" | cut -d'_' -f2)
                        
                        # ... (inside your loop)

                        # 1. Correct the Scenario Prefix (ssp126soc-adapt -> ssp126)
                        SCEN_PREFIX="${scenario%%soc*}"

                        # 2. Correct the SOC Type (ssp126soc-adapt -> ssp126soc-adapt)
                        # Note: Keep the full string as requested for the filename
                        SOC_TYPE="${scenario}"

                        # 3. Rebuild the filename based on the ISIMIP convention
                        # Format: <model>_<climate-forcing>_<bias-adjustment>_<climate-scenario>_<soc-scenario>+<lu-model>_<sens-scenario>_<variable>_<region>_<time-step>_<start-year>_<end-year>
                        # Example result: sdm-gam_gfdl-esm4_w5e5_ssp126_ssp126soc-adapt+image_default_birdpbuffer_global_30year-mean_2041_2070.nc

                        # Rebuild the filename matching the updated Python logic
                        # Format: sdm-<model>_<gcm>_<bias>_<clim_scen>_<full_soc_scenario>+<provider>_...
                        OUT_NAME="sdm-${SDM_LOWER}_${gcm}_w5e5_${SCEN_PREFIX}_${scenario}+${provider}_default_${taxa}pbuffer_global_30year-mean_${START_YR}_${END_YR}.nc"

                        OUT_DIR="$BASE/ISIMIP3/Combined/${period}/${scenario}/${taxa}"

                        # Skip if file already exists and is valid
                        if [[ -f "$OUT_DIR/$OUT_NAME" ]]; then
                            echo "SKIP: $OUT_NAME already exists."
                            continue
                        fi

                        # Logfile setup
                        LOGFILE="$BASE/logs/luf/${taxa}/${sdm}_${MODEL_ARG}_${scenario}_${period}.log"
                        mkdir -p "$(dirname "$LOGFILE")"

                        echo "SUBMITTING: [ $period | $scenario ] Taxa: $taxa | SDM: $sdm | GCM: $gcm | LU: $provider"

                        # Execute Python script in background
                        python3 "$PYTHON_SCRIPT" \
                            --taxa "$taxa" \
                            --scenario "$scenario" \
                            --model "$MODEL_ARG" \
                            --gcm "$gcm" \
                            --period "$period" \
                            --sdm_model "$sdm" \
                            --logfile "$LOGFILE" &

                        ((current_jobs++))
                        
                        # Short sleep to let Xarray/Dask initialize without clashing on metadata
                        sleep 15

                        # Batch job management
                        if [[ $current_jobs -ge $MAX_JOBS ]]; then
                            wait
                            current_jobs=0
                        fi
                    done
                done
            done
        done
    done
done

wait
echo "ALL PROCESSES COMPLETED SUCCESSFULLY"