/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
  readonly VITE_MAPBOX_TOKEN?: string;
  readonly VITE_MAPBOX_PROXY?: string;
  readonly VITE_MAP_STYLE_LIGHT?: string;
  readonly VITE_MAP_STYLE_DARK?: string;
  // Dev preview only (scripts/dev-preview.sh): the branch on :5173 and its data copy.
  readonly VITE_PREVIEW_BRANCH?: string;
  readonly VITE_PREVIEW_DATA?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
