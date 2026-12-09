#!/bin/bash

# ============================================================
# ISIMIP3b LUF PIPELINE - OBSCLIM EXECUTION SCRIPT
# ============================================================

# Paths
BASE="/capacity/occr_davin/mguzman/P1"
PYTHON_SCRIPT="/capacity/occr_davin/mguzman/P1/Approach3_esacci/scripts/1_luf_isimip.py"

# Dimensions
TAXA=("bird" "reptile" "mammal" "amphibian")
SDMMODELS=("gam" "glm" "randomForest")
PERIOD="1981_2010"
SCENARIO="obsclim"

# ============================================================
# EXECUTION
# ============================================================

for taxa in "${TAXA[@]}"; do
    for sdm in "${SDMMODELS[@]}"; do
        
        # Logfile setup
        LOGFILE="$BASE/logs/luf/${taxa}/${sdm}_${SCENARIO}_${PERIOD}.log"
        mkdir -p "$(dirname "$LOGFILE")"

        echo "SUBMITTING: [ $PERIOD | $SCENARIO ] Taxa: $taxa | SDM: $sdm"

        # Execute Python script
        # Note: Model and GCM are passed as 'none'/'obsclim' 
        # as they are handled by the logic inside the Python script
        python3 "$PYTHON_SCRIPT" \
            --taxa "$taxa" \
            --scenario "$SCENARIO" \
            --model "none" \
            --gcm "obsclim" \
            --period "$PERIOD" \
            --sdm_model "$sdm" \
            --logfile "$LOGFILE"

        # Pause briefly to ensure stability
        sleep 5
    done
done

echo "ALL OBSCLIM PROCESSES COMPLETED"