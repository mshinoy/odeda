import { describe, expect, it } from "vitest";
import { inAppBrowser } from "@/features/recap/inApp";

const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15";

describe("inAppBrowser", () => {
  it("names the app whose browser it is", () => {
    expect(inAppBrowser(`${IPHONE} Mobile/15E148 Instagram 350.0.0`)).toBe("Instagram");
    expect(inAppBrowser(`${IPHONE} Mobile/15E148 [FBAN/FBIOS;FBAV/480.0]`)).toBe("Facebook");
  });

  it("leaves real browsers alone", () => {
    expect(inAppBrowser(`${IPHONE} Version/18.0 Mobile/15E148 Safari/604.1`)).toBeNull();
    expect(
      inAppBrowser("Mozilla/5.0 (Linux; Android 15) Chrome/130.0 Mobile Safari/537.36"),
    ).toBeNull();
  });
});
