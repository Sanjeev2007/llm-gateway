import type { Me } from "../api";

// What the pages call a role.
export const ROLE_WORDS: Record<Me["role"], string> = { admin: "Admin", viewer: "Viewer" };
