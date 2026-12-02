# Export aggregate curves only. No patient IDs or row-level clinical data.
# Run from the repository root with its renv environment restored.
for (f in list.files('R', pattern='\\.R$', full.names=TRUE)) source(f)
d <- load_clinical_data()
curves <- list()
for (variable in c('all','hormon','meno','grade')) {
  groups <- if (variable == 'all') list('All patients'=d) else split(d,d[[variable]])
  for (label in names(groups)) {
    x <- groups[[label]]
    grid <- sort(unique(c(0,x$rfstime,365,1095,1825)))
    points <- do.call(rbind,lapply(grid,function(t) km_point(x$rfstime,x$status,t)))
    points$variable <- variable
    points$group <- label
    points$censored <- vapply(grid,function(t) sum(x$rfstime==t & x$status==0),integer(1))
    curves[[length(curves)+1]] <- points
  }
}
write.csv(do.call(rbind,curves),'artifacts/streamlit_survival_curves.csv',row.names=FALSE,na='')
cat('Exported aggregate survival curves from survival ',as.character(packageVersion('survival')),'\n',sep='')
