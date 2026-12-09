#!/bin/bash

# Define base paths for ISIMIP3a historical execution
BASE_INPUT="/capacity/occr_davin/mguzman/P1/data/LU_ISIMIP3a"
BASE_OUTPUT="/capacity/occr_davin/mguzman/P1/ISIMIP3_LU_30yr_means/30yr_means"
LOG_FILE="/capacity/occr_davin/mguzman/P1/ISIMIP3_LU_30yr_means/Scripts/bash/run_histsoc_landuse_log.txt"

# Ensure output directory exists to store the log
mkdir -p "$BASE_OUTPUT"

echo "Historical Job started at: $(date)" > "$LOG_FILE"
echo "------------------------------------------------" >> "$LOG_FILE"
echo "[$(date +'%Y-%m-%d %H:%M:%S')] Starting: histsoc" >> "$LOG_FILE"
echo "------------------------------------------------" >> "$LOG_FILE"

# Run the historical python script and pipe its internal prints to the log file
# Point --input to where the landuse-*.nc files are located inside histsoc
python3 /capacity/occr_davin/mguzman/P1/ISIMIP3_LU_30yr_means/Scripts/1_land_use_histsoc.py \
    --input "$BASE_INPUT/histsoc" \
    --output "$BASE_OUTPUT/histsoc" \
    --label "histsoc" >> "$LOG_FILE" 2>&1

if [ $? -eq 0 ]; then
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] Successfully finished: histsoc" >> "$LOG_FILE"
else
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] ERROR occurred in historical execution" >> "$LOG_FILE"
fi

echo "------------------------------------------------" >> "$LOG_FILE"
echo "Historical processing complete at: $(date)" >> "$LOG_FILE"