export type FloorState = "detected" | "estimated" | "confirmed";

export interface Evidence {
  source_file_id: string | null;
  method: string;
  detail: string;
  raw_label: string | null;
  confidence: number;
}

export interface Floor {
  id: string;
  name: string;
  level_index: number;
  kind: "basement" | "ground" | "upper" | "mezzanine" | "roof";
  category: string;
  elevation_m: number | null;
  height_m: number | null;
  outline: [number, number][] | null;
  rooms: { name: string; x: number; z: number; area_m2: number }[];
  geometry_url: string | null;
  geometry_kind: "source" | "reconstructed";
  visible: boolean;
  state: FloorState;
  confidence: number;
  source_label: string | null;
  evidence: Evidence[];
}

export interface SourceFile {
  id: string;
  filename: string;
  size: number;
  detected_kind: string | null;
  material: string | null;
  status: string;
  notes: string | null;
}

export interface Building {
  id: string;
  name: string;
  status: string;
  summary: {
    base_source?: string;
    notes?: string[];
    conflicts?: string[];
    needs_review?: boolean;
    vision_configured?: boolean;
  };
  created_at: string;
  latest_run_id: string | null;
  files: SourceFile[];
  floors: Floor[];
}

export interface RunEvent {
  t: number;
  stage: string;
  kind:
    | "stage_start"
    | "stage_done"
    | "info"
    | "complete"
    | "error"
    | "needs_input";
  message: string;
  data: Record<string, unknown>;
}

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = res.statusText;
    try {
      msg = (await res.json()).detail ?? msg;
    } catch {
      /* keep status text */
    }
    throw new Error(msg);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export const api = {
  health: () =>
    fetch("/api/health").then(
      json<{ vision_configured: boolean; vision_model: string }>,
    ),
  buildings: () =>
    fetch("/api/buildings").then(
      json<
        {
          id: string;
          name: string;
          status: string;
          floors: number;
          latest_run_id: string | null;
          created_at: string;
        }[]
      >,
    ),
  building: (id: string) => fetch(`/api/buildings/${id}`).then(json<Building>),
  create: (files: File[], name?: string) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    if (name) fd.append("name", name);
    return fetch("/api/buildings", { method: "POST", body: fd }).then(
      json<{ building_id: string; run_id: string }>,
    );
  },
  addFiles: (id: string, files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    return fetch(`/api/buildings/${id}/files`, {
      method: "POST",
      body: fd,
    }).then(json<{ building_id: string; run_id: string }>);
  },
  renameBuilding: (id: string, name: string) =>
    fetch(`/api/buildings/${id}`, {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ name }),
    }).then(json<Building>),
  patchFloor: (
    id: string,
    body: Partial<Pick<Floor, "name" | "category" | "visible">> & {
      state?: "confirmed";
    },
  ) =>
    fetch(`/api/floors/${id}`, {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    }).then(json<Floor>),
  manualFloors: (
    id: string,
    body: { floors_above: number; basements: number; roof: boolean },
  ) =>
    fetch(`/api/buildings/${id}/manual-floors`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    }).then(json<Building>),
  deleteBuilding: (id: string) =>
    fetch(`/api/buildings/${id}`, { method: "DELETE" }).then(json<void>),
  sample: (name: "residence" | "terraces") =>
    fetch(`/api/samples/${name}`, { method: "POST" }).then(
      json<{ building_id: string; run_id: string }>,
    ),
  deleteFloor: (id: string) =>
    fetch(`/api/floors/${id}`, { method: "DELETE" }).then(json<void>),
};
