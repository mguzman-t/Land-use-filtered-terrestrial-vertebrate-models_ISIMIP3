#!/bin/bash

# Define base paths
BASE_INPUT="/capacity/occr_davin/mguzman/P1/data/LU_ISIMIP3b"
BASE_OUTPUT="/capacity/occr_davin/mguzman/P1/ISIMIP3_LU_30yr_means/30yr_means"
LOG_FILE="/capacity/occr_davin/mguzman/P1/ISIMIP3_LU_30yr_means/Scripts/bash/run_landuse_log.txt"

# Ensure output directory exists to store the log
mkdir -p "$BASE_OUTPUT"

# List of scenarios to process
SCENARIOS=("ssp126soc-adapt" "ssp585soc-adapt" "ssp370soc-adapt" "ssp126soc-noadapt" "ssp370soc-noadapt" "ssp585soc-noadapt") 

echo "Job started at: $(date)" > "$LOG_FILE"

for SCE in "${SCENARIOS[@]}"
do
    echo "------------------------------------------------" >> "$LOG_FILE"
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] Starting: $SCE" >> "$LOG_FILE"
    echo "------------------------------------------------" >> "$LOG_FILE"
    
    # Run the python script and pipe its internal prints to the log file as well
    python3 /capacity/occr_davin/mguzman/P1/ISIMIP3_LU_30yr_means/Scripts/1_land_use.py \
        --input "$BASE_INPUT/$SCE" \
        --output "$BASE_OUTPUT/$SCE" \
        --label "$SCE" >> "$LOG_FILE" 2>&1

    if [ $? -eq 0 ]; then
        echo "[$(date +'%Y-%m-%d %H:%M:%S')] Successfully finished: $SCE" >> "$LOG_FILE"
    else
        echo "[$(date +'%Y-%m-%d %H:%M:%S')] ERROR occurred in: $SCE" >> "$LOG_FILE"
    fi
done

echo "------------------------------------------------" >> "$LOG_FILE"
echo "All scenarios complete at: $(date)" >> "$LOG_FILE"