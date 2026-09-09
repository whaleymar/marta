// Vite rewrites BASE_URL to "./" for the relative-base build, so every URL we
// build resolves against the directory the page was served from -- "/marta/api/
// trains" when mounted at /marta, "/api/trains" at the root.  That is why the
// bundle never needs rebuilding when the mount point changes.
const BASE = import.meta.env.BASE_URL;

/** Resolve a root-relative app path (asset or API route) against the mount point. */
export const url = (path) => `${BASE.replace(/\/?$/, "/")}${path.replace(/^\/+/, "")}`;
