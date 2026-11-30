export const SCALES = [{ id: "compact", label: "Compact", z: 0.8 }, { id: "default", label: "Default", z: 0.88 }, { id: "large", label: "Large", z: 1 }] as const;
const KEY = "lemeau.size";

export function getScale(): (typeof SCALES)[number]["id"] {
  try { const v = localStorage.getItem(KEY); if (SCALES.some((s) => s.id === v)) return v as never; } catch { /* storage blocked */ }
  return "default";
}
export function applyScale(id = getScale()) {
  const z = SCALES.find((s) => s.id === id)!.z;
  document.documentElement.style.setProperty("--z", String(z));
  try { localStorage.setItem(KEY, id); } catch { /* storage blocked */ }
}
