import { describe, expect, it } from "vitest";
import { countryName, parsePlaces, placeOf } from "@/features/recap/places/places";

// Real cities, as the list has them: lat*100, lon*100, country, thousands, name.
const LIST = parsePlaces(
  [
    "2517\t5160\tQA\t26\tAl Wakrah",
    "2529\t5142\tQA\t272\tAr Rayyān",
    "2529\t5153\tQA\t345\tDoha",
    "2542\t5151\tQA\t199\tLusail",
    "4071\t-7401\tUS\t8804\tNew York City",
  ].join("\n"),
);

describe("placeOf", () => {
  it("names a start in a suburb after the big city next door", () => {
    // About 3 km west of Doha's middle, 8 km east of Ar Rayyan's.
    expect(placeOf(LIST, 25.29, 51.5)?.name).toBe("Doha");
  });

  it("names a start in a town of its own after that town", () => {
    expect(placeOf(LIST, 25.17, 51.6)?.name).toBe("Al Wakrah");
  });

  it("finds the nearest city for a start out in the desert", () => {
    const found = placeOf(LIST, 25.3, 51.0);
    expect(found?.name).toBe("Ar Rayyān");
    expect(found?.km).toBeGreaterThan(30);
  });

  it("names nothing in the middle of an ocean", () => {
    expect(placeOf(LIST, 0, -30)).toBeNull();
  });

  it("spells out a country", () => {
    expect(countryName("QA")).toBe("Qatar");
  });
});
