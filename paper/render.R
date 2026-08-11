# 編譯論文:Rscript render.R
# 中繼檔由 rmarkdown 於編譯後自動清除(clean = TRUE)。

pandoc::pandoc_activate(quiet = TRUE)

rmarkdown::render(
  "main.Rmd",
  output_file = "main.pdf",
  clean = TRUE,
  quiet = FALSE
)
