export const APP_NAME = 'NexaBI'
export const APP_DESCRIPTION = 'AI-Powered Business Intelligence Platform'
export const APP_TAGLINE = 'Turn Data Into Decisions.'
export const APP_VERSION = '0.9.0'
export const APP_PHASE = 'Phase 6 — AI Foundation'

// Development: Vite (5173) talks to the backend on 8000. Production build: the app is served by the same origin as the API
// (desktop/portable bundle, or a reverse proxy forwarding /api), so the default is the relative path. Override with VITE_API_BASE_URL.
const DEFAULT_API = import.meta.env.DEV ? 'http://localhost:8000/api/v1' : '/api/v1'
export const API_BASE_URL: string = (import.meta.env.VITE_API_BASE_URL ?? DEFAULT_API).replace(
  /\/+$/,
  '',
)

/** Mirrors the backend defaults; the backend is the source of truth and re-validates everything. */
export const MAX_UPLOAD_SIZE_MB = Number(import.meta.env.VITE_MAX_UPLOAD_SIZE_MB ?? 50)
export const ACCEPTED_EXTENSIONS = ['xlsx', 'xls', 'csv'] as const
