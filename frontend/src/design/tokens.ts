// Every colour in the app, for both themes, in one place. Components never hold a hex:
// CSS reads these through the variables `applyTokens` writes, and canvas-drawn things
// (ECharts, deck.gl) read them through `useTokens()`.
//
// The categorical, ramp and status steps come from a validated palette: run, ride, walk and
// swim stay distinguishable under protanopia/deuteranopia with any two side by side
// (map routes), in both themes. Re-run the palette validator before changing a hue.

export type Theme = "light" | "dark";

export interface ColorTokens {
  /** The page behind everything. */
  page: string;
  /** Cards, charts, popovers. */
  surface: string;
  /** Hover washes, skeletons, the track behind a bar. */
  surfaceMuted: string;

  ink: string;
  inkSecondary: string;
  /** Axis labels, captions, placeholders. */
  inkMuted: string;

  border: string;
  gridline: string;
  axis: string;
  focusRing: string;

  /** The filled button and the current page in the nav, and the text on it. */
  primary: string;
  primaryInk: string;
  /** The brand colour where it is read as text: volt on dark, olive on light. */
  accent: string;
  /** The map-like lines behind the page. */
  contour: string;

  /** One fixed colour per activity kind, used for routes, lines and badges alike. */
  kind: {
    run: string;
    ride: string;
    swim: string;
    walk: string;
    strength: string;
    other: string;
  };

  /**
   * The one magnitude scale (pace, HR, elevation, heatmap density), low to high.
   * Every step stays visible on the theme's surface and basemap: in dark mode it runs
   * dark-to-light so high values are the brightest.
   */
  metricRamp: readonly string[];

  /**
   * What a route is coloured by (pace, heart rate, elevation, grade): cool blue for low
   * through yellow to red for high. Several hues, so a lap that is faster than the one
   * before stands out; a one-hue ramp makes every lap look the same. The blue-to-yellow
   * axis stays readable with red-green colour blindness.
   */
  routeRamp: readonly string[];

  /** HR zones 1-5, the same hue as the metric ramp, stepped for ordinal reading. */
  hrZones: readonly [string, string, string, string, string];

  /**
   * Up to five things of the same sort side by side: the compared activities' tracks
   * and their chart lines. Separate from `kind`, because comparing five runs would
   * otherwise be five lines of one colour.
   *
   * Checked by `palette.test.ts`: every pair stays apart under protanopia,
   * deuteranopia and tritanopia, and every colour stays off its theme's surface. Five
   * colours cannot hold the `kind` colours' margin — that is the geometry of
   * colour-blind vision, not a shortcut — so the series also carry a legend.
   */
  series: readonly [string, string, string, string, string];

  status: {
    good: string;
    warning: string;
    serious: string;
    critical: string;
  };

  /** Text colour for a delta that is good news (▲ faster, ▼ resting HR). */
  deltaGood: string;
  deltaBad: string;

  /** The lift under a card: a contact shadow and a soft one, deeper on the dark page. */
  shadowCard: string;

  /** The hovered-sample dot on maps and the crosshair on charts. */
  cursor: string;
}

// "Night sprint", the look the landing page and /wrapped share: deep teal-black, contour
// lines, volt lime and pink. Volt cannot be read on a light page, so light uses a dark
// olive wherever the dark theme uses volt.
const night = "#071d24";
const contour = "#1f4b57";
const volt = "#c8f135";
const olive = "#4d6b00";
const pink = "#ff4f7b";

const status = {
  good: "#0ca30c",
  warning: "#fab219",
  serious: "#ec835a",
  critical: "#d03b3b",
};

export const colorTokens: Record<Theme, ColorTokens> = {
  light: {
    page: "#f1f6ec",
    surface: "#ffffff",
    surfaceMuted: "#e3ede8",
    ink: night,
    inkSecondary: "#2f4a52",
    inkMuted: "#4b676f",
    border: "rgba(7, 29, 36, 0.14)",
    gridline: "#d3e2dd",
    axis: "#b9ccc8",
    focusRing: olive,
    primary: night,
    primaryInk: volt,
    accent: olive,
    contour: "#d3e2dd",
    kind: {
      run: olive,
      ride: "#9d174d",
      swim: "#0284c7",
      walk: "#4338ca",
      strength: "#54727a",
      other: "#54727a",
    },
    metricRamp: ["#7fbfba", "#5fa9a6", "#438f90", "#2f7579", "#215c63", "#14444d", night],
    routeRamp: ["#2a78d6", "#34a8b8", "#5dbb6e", "#c9cf3f", "#f2b02b", "#ec7a2a", "#d63a2f"],
    hrZones: ["#7fbfba", "#438f90", "#2f7579", "#14444d", night],
    series: [olive, "#db2777", "#4338ca", night, "#38bdf8"],
    status,
    deltaGood: "#006300",
    deltaBad: "#c22f45",
    shadowCard: "0 1px 2px rgba(7, 29, 36, 0.06), 0 10px 28px -10px rgba(7, 29, 36, 0.18)",
    cursor: night,
  },
  dark: {
    page: night,
    surface: "#0c2831",
    surfaceMuted: "#12333d",
    ink: "#eef6f4",
    inkSecondary: "#a9c2c4",
    inkMuted: "#8fb3bb",
    border: contour,
    gridline: "#17404b",
    axis: "#2c5a66",
    focusRing: volt,
    primary: volt,
    primaryInk: night,
    accent: volt,
    contour,
    kind: {
      run: volt,
      ride: pink,
      swim: "#7c6cf0",
      walk: "#4cc3ff",
      strength: "#8fb3bb",
      other: "#8fb3bb",
    },
    metricRamp: ["#2a6b73", "#2f8580", "#3c9f7c", "#58b771", "#7fcd5c", "#a5e047", volt],
    routeRamp: ["#2a78d6", "#34a8b8", "#5dbb6e", "#c9cf3f", "#f2b02b", "#ec7a2a", "#d63a2f"],
    hrZones: ["#2a6b73", "#3c9f7c", "#58b771", "#a5e047", volt],
    series: [volt, pink, "#4cc3ff", "#7c6cf0", "#2f8fbf"],
    status: { ...status, critical: "#ff6b6b" },
    deltaGood: "#3ddc84",
    deltaBad: "#ff7a9a",
    shadowCard: "0 1px 2px rgba(0, 0, 0, 0.5), 0 12px 32px -10px rgba(0, 0, 0, 0.7)",
    cursor: "#ffffff",
  },
};

/**
 * CSS variables for the chrome. The shadcn names (`--background`, `--card`, ...) are
 * mapped here so its components follow the same tokens; our own are prefixed `--ga-`.
 */
export function cssVariables(t: ColorTokens): Record<string, string> {
  return {
    "--background": t.page,
    "--foreground": t.ink,
    "--card": t.surface,
    "--card-foreground": t.ink,
    "--popover": t.surface,
    "--popover-foreground": t.ink,
    "--primary": t.primary,
    "--primary-foreground": t.primaryInk,
    "--secondary": t.surfaceMuted,
    "--secondary-foreground": t.ink,
    "--muted": t.surfaceMuted,
    "--muted-foreground": t.inkMuted,
    "--accent": t.surfaceMuted,
    "--accent-foreground": t.ink,
    "--destructive": t.status.critical,
    "--border": t.border,
    "--input": t.border,
    "--ring": t.focusRing,

    "--ga-ink-secondary": t.inkSecondary,
    "--ga-brand": t.accent,
    "--ga-contour": t.contour,
    "--ga-kind-run": t.kind.run,
    "--ga-kind-ride": t.kind.ride,
    "--ga-kind-swim": t.kind.swim,
    "--ga-kind-walk": t.kind.walk,
    "--ga-kind-strength": t.kind.strength,
    "--ga-kind-other": t.kind.other,
    "--ga-delta-good": t.deltaGood,
    "--ga-delta-bad": t.deltaBad,
    "--ga-shadow-card": t.shadowCard,
    "--ga-status-good": t.status.good,
    "--ga-status-warning": t.status.warning,
    "--ga-status-serious": t.status.serious,
    "--ga-status-critical": t.status.critical,
  };
}

/** Writes the theme's variables onto <html> and sets the `dark` class shadcn keys off. */
export function applyTokens(theme: Theme, root: HTMLElement = document.documentElement): void {
  for (const [name, value] of Object.entries(cssVariables(colorTokens[theme]))) {
    root.style.setProperty(name, value);
  }
  root.classList.toggle("dark", theme === "dark");
  root.style.colorScheme = theme;
}

/**
 * The recap video's own colours. It is a picture to post, so it does not follow the app's
 * theme: the person picks light or dark for the video itself.
 */
export const recapColors = {
  light: {
    page: "#f1f6ec",
    ink: "#071d24",
    muted: "#54727a",
    faint: "#b9ccc8",
    contour: "#d3e2dd",
    /** The dial's round map, a step off the page. */
    disc: "#e3ede8",
    stripe: "#ff4f7b",
    run: "#6a8f00",
    ride: "#9d174d",
    walk: "#4338ca",
  },
  // "Night sprint". Volt, pink and sky stay apart for the common kinds of colour blindness,
  // by lightness as much as by hue.
  dark: {
    page: "#071d24",
    ink: "#f4fbe9",
    muted: "#8fb3bb",
    faint: "#2c5a66",
    contour: "#1f4b57",
    disc: "#0c2831",
    stripe: "#ff4f7b",
    run: "#c8f135",
    ride: "#ff4f7b",
    walk: "#4cc3ff",
  },
} as const;
