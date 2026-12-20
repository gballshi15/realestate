import { create } from "zustand";
import { api, type Building, type Floor } from "./api";

type CameraCommand = {
  kind: "reset" | "zoomIn" | "zoomOut" | "frame" | "plan";
  n: number;
};

interface WorkspaceState {
  building: Building | null;
  selectedId: string | null;
  hoveredId: string | null;
  isolate: boolean;
  exploded: boolean;
  colorByCategory: boolean;
  camera: CameraCommand;
  error: string | null;
  load: (id: string) => Promise<void>;
  select: (id: string | null) => void;
  hover: (id: string | null) => void;
  step: (dir: 1 | -1) => void;
  toggle: (key: "isolate" | "exploded" | "colorByCategory") => void;
  fullBuilding: () => void;
  cameraCmd: (kind: CameraCommand["kind"]) => void;
  planView: () => void;
  updateFloor: (
    id: string,
    patch: Partial<Pick<Floor, "name" | "category" | "visible">> & {
      state?: "confirmed";
    },
  ) => Promise<void>;
  removeFloor: (id: string) => Promise<void>;
  renameBuilding: (name: string) => Promise<void>;
}

export const useWorkspace = create<WorkspaceState>((set, get) => ({
  building: null,
  selectedId: null,
  hoveredId: null,
  isolate: false,
  exploded: false,
  colorByCategory: false,
  camera: { kind: "reset", n: 0 },
  error: null,

  load: async (id) => {
    try {
      const building = await api.building(id);
      set({ building, error: null });
    } catch (e) {
      set({ error: (e as Error).message });
    }
  },
  select: (id) =>
    set((s) => ({ selectedId: id, isolate: id ? s.isolate : false })),
  hover: (id) => set({ hoveredId: id }),
  step: (dir) => {
    const { building, selectedId } = get();
    if (!building) return;
    const floors = [...building.floors].sort(
      (a, b) => a.level_index - b.level_index,
    );
    const i = floors.findIndex((f) => f.id === selectedId);
    const next =
      i < 0
        ? floors[dir > 0 ? 0 : floors.length - 1]
        : floors[Math.min(floors.length - 1, Math.max(0, i + dir))];
    set({ selectedId: next?.id ?? null });
  },
  toggle: (key) => set((s) => ({ [key]: !s[key] }) as Partial<WorkspaceState>),
  fullBuilding: () => {
    const { building } = get();
    set({ selectedId: null, isolate: false, exploded: false });
    building?.floors
      .filter((f) => !f.visible)
      .forEach((f) => get().updateFloor(f.id, { visible: true }));
    get().cameraCmd("frame");
  },
  cameraCmd: (kind) => set((s) => ({ camera: { kind, n: s.camera.n + 1 } })),
  // Top-down view; a selected floor is isolated first so the floors above don't hide it.
  planView: () => {
    if (get().selectedId) set({ isolate: true });
    get().cameraCmd("plan");
  },

  updateFloor: async (id, patch) => {
    const before = get().building;
    if (!before) return;
    // Optimistic: the UI changes at once, the server confirms.
    set({
      building: {
        ...before,
        floors: before.floors.map((f) =>
          f.id === id ? { ...f, ...patch } : f,
        ),
      },
    });
    try {
      const saved = await api.patchFloor(id, patch);
      const cur = get().building!;
      set({
        building: {
          ...cur,
          floors: cur.floors.map((f) => (f.id === id ? saved : f)),
        },
      });
    } catch (e) {
      set({
        building: before,
        error: `Could not save: ${(e as Error).message}`,
      });
    }
  },
  removeFloor: async (id) => {
    const before = get().building;
    if (!before) return;
    set({
      building: { ...before, floors: before.floors.filter((f) => f.id !== id) },
      selectedId: null,
    });
    try {
      await api.deleteFloor(id);
    } catch (e) {
      set({
        building: before,
        error: `Could not remove: ${(e as Error).message}`,
      });
    }
  },
  renameBuilding: async (name) => {
    const b = get().building;
    if (!b || !name.trim()) return;
    set({ building: { ...b, name } });
    try {
      await api.renameBuilding(b.id, name);
    } catch (e) {
      set({ building: b, error: `Could not save: ${(e as Error).message}` });
    }
  },
}));
