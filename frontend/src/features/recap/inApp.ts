// Instagram and friends open links in their own browser, where saving a file often does
// nothing. Told apart by the user agent, which is all there is to go on.
const APPS: [string, RegExp][] = [
  ["Instagram", /Instagram/],
  ["Facebook", /FBAN|FBAV|FB_IAB/],
  ["TikTok", /TikTok|musical_ly|BytedanceWebview/],
  ["Snapchat", /Snapchat/],
  ["LinkedIn", /LinkedInApp/],
  ["Line", /\bLine\//],
];

/** The app whose built-in browser this is, or null for a browser of its own. */
export function inAppBrowser(userAgent: string): string | null {
  return APPS.find(([, pattern]) => pattern.test(userAgent))?.[0] ?? null;
}
