/** "fenix 8 - 43mm, AMOLED" -> "Fenix 8": the part before the first dash or comma, capitalised. */
export function shortWatch(name: string | null | undefined): string | null {
  if (!name) return null;
  const head = name.split(/\s[-–]\s|,/)[0]?.trim() ?? "";
  return head ? head.charAt(0).toUpperCase() + head.slice(1) : null;
}
