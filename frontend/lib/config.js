// Single place for frontend configuration.
//
// The browser never talks to the backend directly: it calls this site's own /api/*, which Next.js forwards to
// the backend (next.config.js). Same origin means the HttpOnly session cookie is sent automatically and no
// cross-site cookie rules get in the way.
const DEV_BACKEND_URL = "http://localhost:8000";

/** Backend URL used by the Next.js server (the /api proxy and server-side rendering), never by the browser. */
export const BACKEND_URL = (process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || DEV_BACKEND_URL).replace(/\/$/, "");

/** Base for API calls made in the browser: this site itself. */
export const API_URL = "";

/** Backend URL used during server-side rendering. */
export const SERVER_API_URL = BACKEND_URL;

/** Public site URL, used for canonical and Open Graph links. Falls back to the request host. */
export const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL || "").replace(/\/$/, "");

/** Firebase web app settings (public by design: access is controlled by Firebase Auth and firestore.rules). */
export const FIREBASE_CONFIG = {
  apiKey: process.env.NEXT_PUBLIC_FIREBASE_API_KEY || "",
  authDomain: process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN || "",
  projectId: process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID || "",
  appId: process.env.NEXT_PUBLIC_FIREBASE_APP_ID || "",
};

/** Without these settings the site falls back to Google sign-in through the backend. */
export const FIREBASE_ENABLED = Boolean(FIREBASE_CONFIG.apiKey && FIREBASE_CONFIG.projectId);
