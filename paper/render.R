# 編譯論文:Rscript render.R [main|summary|onepager_zh|onepager_en]
# 不帶參數則四份都編。中繼檔由 rmarkdown 於編譯後自動清除(clean = TRUE)。

pandoc::pandoc_activate(quiet = TRUE)

args <- commandArgs(trailingOnly = TRUE)
targets <- if (length(args)) args else
  c("main", "summary", "onepager_zh", "onepager_en")

for (t in targets) {
  rmarkdown::render(
    paste0(t, ".Rmd"),
    output_file = paste0(t, ".pdf"),
    clean = TRUE,
    quiet = FALSE
  )
}
