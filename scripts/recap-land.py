#!/usr/bin/env python3
"""Make the recap's world outline from Natural Earth's 1:110m land polygons.

The Dial style turns a globe between places; this is the land drawn on it. Fetched only
with the list of cities, never sent anywhere.

    curl -LO https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_land.geojson
    python3 scripts/recap-land.py ne_110m_land.geojson frontend/src/features/recap/places/land.txt

One ring per line: longitude and latitude in tenths of a degree, alternating, space-separated.
Natural Earth is public domain (https://www.naturalearthdata.com/about/terms-of-use/).
"""
import json
import sys


def main(source: str, target: str) -> None:
    rings = []
    for feature in json.load(open(source, encoding="utf-8"))["features"]:
        geometry = feature["geometry"]
        polygons = (
            [geometry["coordinates"]]
            if geometry["type"] == "Polygon"
            else geometry["coordinates"]
        )
        for polygon in polygons:
            for ring in polygon:
                points = []
                for lon, lat in ring:
                    point = (round(lon * 10), round(lat * 10))
                    if not points or points[-1] != point:
                        points.append(point)
                if len(points) >= 4:
                    rings.append(" ".join(f"{x} {y}" for x, y in points))
    with open(target, "w", encoding="utf-8", newline="\n") as out:
        out.write("\n".join(rings) + "\n")
    print(f"{len(rings)} rings written to {target}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
