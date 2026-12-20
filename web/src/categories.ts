export const CATEGORIES = [
  { id: "unassigned", label: "Unassigned", color: "#c4c0b8" },
  { id: "residential", label: "Residential", color: "#6e8b74" },
  { id: "commercial", label: "Commercial", color: "#b86b4b" },
  { id: "office", label: "Office", color: "#5b7ba6" },
  { id: "hospitality", label: "Hospitality", color: "#9a6fa0" },
  { id: "parking", label: "Parking", color: "#7d7d7d" },
  { id: "common_areas", label: "Common areas", color: "#4e9a9a" },
  { id: "other", label: "Other", color: "#a59a82" },
] as const;

export type CategoryId = (typeof CATEGORIES)[number]["id"];

export function category(id: string) {
  return CATEGORIES.find((c) => c.id === id) ?? CATEGORIES[0];
}
