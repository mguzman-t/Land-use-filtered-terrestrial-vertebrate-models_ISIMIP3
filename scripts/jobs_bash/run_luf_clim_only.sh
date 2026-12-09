#!/bin/bash

# ============================================================
# ISIMIP3b CLIMATE-ONLY PIPELINE
# ============================================================

# Paths
BASE="/capacity/occr_davin/mguzman/P1"
PYTHON_SCRIPT="$BASE/Approach3_esacci/scripts/1.1_luf_isimip_climOnly.py"

# Dimensions
TAXA=("amphibian" "reptile" "mammal" "bird")
SDMMODELS=("gam" "randomForest" "glm")
PERIODS=("2071_2100" "2041_2070")
GCM_LIST=("gfdl-esm4" "ipsl-cm6a-lr" "mpi-esm1-2-hr" "mri-esm2-0" "ukesm1-0-ll")

# Scenarios for future climate (SSP1-RCP2.6, SSP3-RCP7.0, SSP5-RCP8.5)
SCENARIOS=("ssp126" "ssp370" "ssp585")

# Parallelization control
MAX_JOBS=1
current_jobs=0

# ============================================================
# EXECUTION LOOPS
# ============================================================

for period in "${PERIODS[@]}"; do
    for scenario in "${SCENARIOS[@]}"; do
        for gcm in "${GCM_LIST[@]}"; do
        
            for sdm in "${SDMMODELS[@]}"; do
                SDM_LOWER=$(echo "$sdm" | tr '[:upper:]' '[:lower:]')
                    
                for taxa in "${TAXA[@]}"; do
                        
                    START_YR=$(echo "$period" | cut -d'_' -f1)
                    END_YR=$(echo "$period" | cut -d'_' -f2)
                    
                    # Clean scenario name for file naming
                    SCEN_PREFIX="${scenario%%soc*}"

                    # Output naming follows the "clim-only" and "histsoc" convention
                    OUT_NAME="sdm-${SDM_LOWER}_${gcm}_w5e5_${SCEN_PREFIX}_histsoc_clim-only_${taxa}prob_global_30year-mean_${START_YR}_${END_YR}.nc"
                    OUT_DIR="$BASE/Approach3_esacci/New_LUF_hybrid_mean/Suit_ClimOnly/${period}/${scenario}/${taxa}"
                    
                    # Ensure directory exists
                    mkdir -p "$OUT_DIR"

                    if [[ -f "$OUT_DIR/$OUT_NAME" ]]; then
                        echo "SKIP: $OUT_NAME already exists."
                        continue
                    fi

                    LOGFILE="$BASE/logs/luf_clim_only/${taxa}/${sdm}_${gcm}_${scenario}_${period}.log"
                    mkdir -p "$(dirname "$LOGFILE")"

                    echo "SUBMITTING CLIM-ONLY: [ $period | $scenario ] Taxa: $taxa | SDM: $sdm | GCM: $gcm"

                    # Python call to match the argparse in 1.1_luf_isimip_climOnly.py script
                    python3 "$PYTHON_SCRIPT" \
                            --taxa "$taxa" \
                            --scenario "$scenario" \
                            --gcm "$gcm" \
                            --period "$period" \
                            --sdm_model "$sdm" \
                            --logfile "$LOGFILE" &

                    ((current_jobs++))
                    
                    # Small stagger to prevent simultaneous I/O spikes
                    sleep 2

                    if [[ $current_jobs -ge $MAX_JOBS ]]; then
                        wait
                        current_jobs=0
                    fi
                done
            done
        done
    done
done

wait
echo "ALL CLIMATE-ONLY PROCESSES COMPLETED"