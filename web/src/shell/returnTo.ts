/** Where to go after signing in. Only local paths are accepted (no open redirects). */
export const DEFAULT_RETURN_TO = "/";

// Control characters, as the server also refuses them.
// eslint-disable-next-line no-control-regex
const CONTROL = /[\u0000-\u001f]/;

function decodeRepeatedly(path: string): string {
  let decoded = path;
  for (let i = 0; i < 3; i++) {
    try {
      decoded = decodeURIComponent(decoded);
    } catch {
      return decoded;
    }
  }
  return decoded;
}

/** `raw` is the `return_to` query value; anything that is not a safe local path becomes `/`. */
export function safeReturnTo(raw: string | null | undefined): string {
  if (!raw) return DEFAULT_RETURN_TO;
  const decoded = decodeRepeatedly(raw);
  for (const candidate of [raw, decoded]) {
    if (
      !candidate.startsWith("/") ||
      candidate.startsWith("//") ||
      candidate.includes("\\") ||
      CONTROL.test(candidate) ||
      /^\/api(\/|$|\?|#)/.test(candidate) ||
      /^\/sign-in(\/|$|\?|#)/.test(candidate)
    ) {
      return DEFAULT_RETURN_TO;
    }
  }
  return raw;
}

/** The server-side login URL that returns to `returnTo` after Auth0. */
export function loginHref(returnTo: string): string {
  return `/api/auth/login?return_to=${encodeURIComponent(returnTo)}`;
}
