#!/usr/bin/env python3
"""Make the recap's offline list of cities from GeoNames' `cities15000.zip`.

The public recap names the place of each activity without sending a route anywhere: the
browser fetches this whole list (only when a style that shows places is picked) and looks
the nearest city up itself.

    curl -O https://download.geonames.org/export/dump/cities15000.zip
    python3 scripts/recap-places.py cities15000.zip frontend/src/features/recap/places/cities.txt

One line per city with at least 15,000 people (small neighbourhoods left out), sorted by latitude:
`lat*100 <TAB> lon*100 <TAB> country code <TAB> people in thousands <TAB> name`.
A hundredth of a degree is about a kilometre, close enough to tell one city from the next.
Names outside the Latin script use GeoNames' ASCII name, which the video's font can draw.

GeoNames data is CC BY 4.0 (https://www.geonames.org/, https://creativecommons.org/licenses/by/4.0/);
the page credits it where place names are offered.
"""
import sys
import zipfile


def latin(text: str) -> bool:
    return all(ord(c) < 0x250 or 0x1E00 <= ord(c) <= 0x1EFF for c in text)


def main(source: str, target: str) -> None:
    rows = []
    with zipfile.ZipFile(source) as archive:
        for line in archive.read(archive.namelist()[0]).decode("utf-8").splitlines():
            cells = line.split("\t")
            # A section of a city (PPLX) is mostly a neighbourhood, and the city names the
            # place better; the big ones (Navi Mumbai, Shinjuku) are places in their own right.
            if cells[7] == "PPLX" and int(cells[14] or 0) < 100_000:
                continue
            name = cells[1] if latin(cells[1]) else cells[2]
            people = max(1, round(int(cells[14] or 0) / 1000))
            rows.append(
                (round(float(cells[4]) * 100), round(float(cells[5]) * 100), cells[8], people, name)
            )
    rows.sort()
    with open(target, "w", encoding="utf-8", newline="\n") as out:
        for lat, lon, country, people, name in rows:
            out.write(f"{lat}\t{lon}\t{country}\t{people}\t{name}\n")
    print(f"{len(rows)} cities written to {target}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
