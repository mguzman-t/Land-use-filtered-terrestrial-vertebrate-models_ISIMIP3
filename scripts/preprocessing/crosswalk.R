library(dplyr)
library(tidyr)

# ============================================================
# 0. CONFIGURATION & PATHS
# ============================================================
taxa_list <- list(
  "bird"      = "AVES",
  "mammal"    = "MAMMALIA",
  "reptile"   = "REPTILIA",
  "amphibian" = "AMPHIBIA"
)

affinities <- list(
  "amphibian" = c("secondary_forests" = 1.000, "secondary_nonforests" = 0.079, "pastures"= 0.079, "urbanareas" = 0.104, "cropland_rainfed" = 0.127, "cropland_irrigated"= 0.101),
  "bird"      = c("secondary_forests" = 0.988, "secondary_nonforests" = 0.020, "pastures"= 0.020, "urbanareas" = 0.036,"cropland_rainfed" = 0.115, "cropland_irrigated" = 0.083),
  "mammal"    = c("secondary_forests" = 0.557, "secondary_nonforests" = 0.053, "pastures"= 0.053, "urbanareas" = 0.086,"cropland_rainfed" = 0.102, "cropland_irrigated" = 0.076),
  "reptile"   = c("secondary_forests" = 1.000, "secondary_nonforests" = 0.507, "pastures"= 0.507, "urbanareas" = 0.890, "cropland_rainfed" = 0.425, "cropland_irrigated" = 0.299)
)

suit_scores <- c("suitable" = 1.0, "marginal" = 0.0)
base_path <- "/capacity/occr_davin/mguzman/P1/ISIMIP_dataset/LUF_git/data/habitats_med_high"
new_path  <- "/capacity/occr_davin/mguzman/P1/ISIMIP_dataset/LUF_git/data/"

expected_subcategories <- c(paste0("1_", 1:9), paste0("2_", 1:2), paste0("3_", 1:8), 
                            paste0("4_", 1:7), paste0("5_", 1:18), "6", 
                            paste0("7_", 1:2), paste0("8_", 1:3), 
                            paste0("14_", 1:6), paste0("15_", 1:10))

# ============================================================
# 1. LOAD & NORMALIZE GLOBAL MAPPING DATA
# ============================================================

# 1a. Process Crosswalk with Row-Based Normalization (Restoring original names logic)
crosswalk_raw <- read.csv(file.path(base_path, "crosswalk_iucn_lumb_esacci.csv"), stringsAsFactors = FALSE)
crosswalk_raw <- crosswalk_raw[, colSums(!is.na(crosswalk_raw)) > 0]
names(crosswalk_raw) <- gsub("^X", "", names(crosswalk_raw))
names(crosswalk_raw) <- gsub("\\.", "_", names(crosswalk_raw))

crosswalk_long <- crosswalk_raw %>%
  pivot_longer(cols = -esa_cci_class, names_to = "iucn_code", values_to = "or_value") %>%
  mutate(or_value = as.numeric(or_value)) %>%
  filter(!is.na(or_value) & or_value > 0) %>%
  group_by(esa_cci_class) %>%
  mutate(
    row_min = min(or_value, na.rm = TRUE),
    row_max = max(or_value, na.rm = TRUE),
    lumb_weight = if_else(row_max == row_min, 
                          1.0, 
                          0.5 + (0.5 * (or_value - row_min) / (row_max - row_min)))
  ) %>%
  ungroup() %>%
  select(esa_cci_class, iucn_code, lumb_weight)

# 1b. Expand subcategories
existing_codes <- unique(crosswalk_long$iucn_code)
missing_subcats <- expected_subcategories[!expected_subcategories %in% existing_codes]

expanded_rows <- lapply(missing_subcats, function(subcat) {
  parent <- gsub("_.*", "", subcat)
  parent_rows <- crosswalk_long %>% filter(iucn_code == parent)
  if (nrow(parent_rows) > 0) { parent_rows %>% mutate(iucn_code = subcat) } else NULL
})

crosswalk_final <- bind_rows(crosswalk_long, bind_rows(expanded_rows))

# 1c. Process ISIMIP Semantic Mask
isimip_semantic <- read.csv(file.path(base_path, "esa_cci_isimip.csv"), 
                            stringsAsFactors = FALSE, check.names = FALSE)

isimip_mask_long <- isimip_semantic %>%
  pivot_longer(cols = -esa_cci_class, names_to = "ISIMIP_variable", values_to = "is_linked") %>%
  filter(is_linked == 1)

# ============================================================
# 2. MAIN PROCESSING LOOP (SENSITIVITY VERSION)
# ============================================================
for (target in names(taxa_list)) {
  
  class_name <- taxa_list[[target]]
  message(paste0(">>> PROCESSING SENSITIVITY TEST: ", class_name))
  
  master_path <- file.path(base_path, paste0(class_name, "_habitat_master_filtered.csv"))
  if (!file.exists(master_path)) {
    warning(paste("File missing for", class_name, "- skipping.")); next
  }
  
  master_table <- read.csv(master_path, stringsAsFactors = FALSE)
  current_affinities <- affinities[[target]]
  
  # Join base data once
  base_data <- master_table %>%
    filter(possibly_extinct == "FALSE") %>%
    inner_join(crosswalk_final, by = c("code" = "iucn_code")) %>%
    inner_join(isimip_mask_long, by = "esa_cci_class") %>%
    mutate(
      suit_val = suit_scores[tolower(suitability)],
      suit_val = if_else(is.na(suit_val), 0, suit_val),
      base_suitability = lumb_weight * suit_val
    )
  
  # --- OUTPUT A: Lumbierres Only ---
  lumb_output <- base_data %>%
    filter(base_suitability > 0) %>%
    group_by(sis_taxon_id, species, ISIMIP_variable) %>%
    summarise(best_suitability = mean(base_suitability, na.rm = TRUE), .groups = "drop") %>%
    pivot_wider(names_from = ISIMIP_variable, 
                values_from = best_suitability, 
                values_fill = 0)
  
  # --- OUTPUT B: Full Affinity ---
  aff_output <- base_data %>%
    mutate(
      aff_idx = match(ISIMIP_variable, names(current_affinities)),
      final_val = if_else(!is.na(aff_idx), 
                          base_suitability * unname(current_affinities[aff_idx]), 
                          base_suitability)
    ) %>%
    filter(final_val > 0) %>%
    group_by(sis_taxon_id, species, ISIMIP_variable) %>%
    summarise(best_suitability = mean(final_val, na.rm = TRUE), .groups = "drop") %>%
    pivot_wider(names_from = ISIMIP_variable, 
                values_from = best_suitability, 
                values_fill = 0)
  
  # ============================================================
  # 3. SAVE OUTPUTS
  # ============================================================
  # Save Test A
  out_dir_lumb <- file.path(new_path, "Lumbierres_only_mean")
  if (!dir.exists(out_dir_lumb)) dir.create(out_dir_lumb, recursive = TRUE)
  write.csv(lumb_output, file.path(out_dir_lumb, paste0(target, "_ISIMIP_lumb.csv")), row.names = FALSE)
  
  # Save Test B
  out_dir_aff <- file.path(new_path, "Full_affinity_mean")
  if (!dir.exists(out_dir_aff)) dir.create(out_dir_aff, recursive = TRUE)
  write.csv(aff_output, file.path(out_dir_aff, paste0(target, "_ISIMIP_aff.csv")), row.names = FALSE)
  
  message(paste0("DONE: ", target))
}