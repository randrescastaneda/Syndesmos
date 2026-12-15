report <- function(labor, transfers, cpi = NULL) {
  amount <- labor + transfers
  if (is.null(cpi)) return(amount)
  prices::deflate(amount, cpi)
}
