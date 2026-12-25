# cities.txt

The cities the recap's Timeline style names starts by: every place in GeoNames' `cities15000`
(at least 15,000 people), with small neighbourhoods (PPLX under 100,000) left out. Made by
`scripts/recap-places.py`, which also says the format.

Source: [GeoNames](https://www.geonames.org/), `https://download.geonames.org/export/dump/cities15000.zip`,
downloaded 2026-12-25. Licence: [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/).
Trimmed to coordinates (to a hundredth of a degree), country code, population in thousands
and name. The pages that offer Timeline credit GeoNames.

# land.txt

The land the Dial's globe draws between places: Natural Earth's 1:110m land polygons
(`ne_110m_land.geojson` from github.com/nvkelso/natural-earth-vector), downloaded 2026-12-25,
in tenths of a degree. Made by `scripts/recap-land.py`. Natural Earth is public domain.
