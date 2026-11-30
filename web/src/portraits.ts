export const PORTRAITS = [
  { id: "ava_01", name: "Ava", label: "Long dark hair" },
  { id: "f_02", name: "Nora", label: "Auburn hair, glasses" },
  { id: "f_03", name: "Selah", label: "Dark waves" },
  { id: "m_01", name: "Andrew", label: "Short fade, beard" },
  { id: "m_02", name: "Theo", label: "Dark curls, glasses" },
  { id: "m_03", name: "Marcus", label: "Dark curls, clean-shaven" },
] as const;
export const ACCENTS = ["#634BFC", "#1AA39A", "#D6457A", "#D9822B", "#3B5BDB"] as const;
export const portraitUrl = (id: string) => `/portraits/${id}.webp`;
export const isPortrait = (id: string) => PORTRAITS.some((p) => p.id === id);
export const defaultName = (id: string) => PORTRAITS.find((p) => p.id === id)?.name ?? "Ava";
