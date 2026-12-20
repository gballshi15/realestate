import { lazy, Suspense, useEffect } from "react";
import { Sidebar } from "../components/Sidebar";
import { InfoPanel } from "../components/InfoPanel";
const BuildingScene = lazy(() => import("../three/BuildingScene"));
import { useWorkspace } from "../store";
import { go } from "../App";

function ToolBtn({
  label,
  onClick,
  active,
  children,
  wide,
}: {
  label: string;
  onClick: () => void;
  active?: boolean;
  children: React.ReactNode;
  wide?: boolean;
}) {
  return (
    <button
      type="button"
      title={label}
      aria-label={wide ? undefined : label}
      aria-pressed={active}
      onClick={onClick}
      className={`h-8 ${wide ? "px-3 gap-1.5" : "w-8"} flex items-center justify-center rounded-md border-0 text-[12.5px] whitespace-nowrap ${
        active ? "bg-ink text-white" : "bg-transparent text-ink hover:bg-hover"
      }`}
    >
      {children}
    </button>
  );
}

const Icon = ({ d }: { d: string }) => (
  <svg
    width="15"
    height="15"
    viewBox="0 0 16 16"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.4"
    aria-hidden="true"
  >
    <path d={d} />
  </svg>
);

function Toolbar() {
  const camPlan = useWorkspace((s) => s.camera.kind === "plan");
  const planView = useWorkspace((s) => s.planView);
  const {
    exploded,
    isolate,
    colorByCategory,
    selectedId,
    toggle,
    cameraCmd,
    fullBuilding,
  } = useWorkspace();
  return (
    <div className="absolute z-30 left-4 bottom-4 flex items-center gap-0.5 bg-white/95 backdrop-blur border border-line rounded-[10px] p-1 shadow-[0_4px_16px_rgba(28,27,25,.05)]">
      <ToolBtn label="Zoom in" onClick={() => cameraCmd("zoomIn")}>
        <Icon d="M8 3.5v9M3.5 8h9" />
      </ToolBtn>
      <ToolBtn label="Zoom out" onClick={() => cameraCmd("zoomOut")}>
        <Icon d="M3.5 8h9" />
      </ToolBtn>
      <ToolBtn label="Reset camera" onClick={() => cameraCmd("reset")}>
        <Icon d="M3 8a5 5 0 1 0 1.5-3.5M3 2.5v2.5h2.5" />
      </ToolBtn>
      <span className="w-px h-5 bg-line mx-1" />
      <ToolBtn
        wide
        label="Full building"
        onClick={fullBuilding}
        active={!selectedId && !exploded && !isolate}
      >
        Full building
      </ToolBtn>
      <ToolBtn
        wide
        label="Exploded"
        onClick={() => toggle("exploded")}
        active={exploded}
      >
        Exploded
      </ToolBtn>
      <ToolBtn
        wide
        label={selectedId ? "Plan view of the selected floor" : "Plan view"}
        onClick={planView}
        active={camPlan}
      >
        Plan
      </ToolBtn>
      <ToolBtn
        wide
        label="Isolate floor"
        onClick={() => selectedId && toggle("isolate")}
        active={isolate}
      >
        <span className={selectedId ? "" : "opacity-40"}>Isolate</span>
      </ToolBtn>
      <ToolBtn
        wide
        label="Colour by category"
        onClick={() => toggle("colorByCategory")}
        active={colorByCategory}
      >
        Categories
      </ToolBtn>
    </div>
  );
}

export default function Workspace({ buildingId }: { buildingId: string }) {
  const { building, load, error, selectedId, step, fullBuilding, select } =
    useWorkspace();

  useEffect(() => {
    select(null);
    load(buildingId);
  }, [buildingId, load, select]);

  // A building whose files gave no floors goes back to its run page, where the floor count can be entered.
  useEffect(() => {
    if (
      building?.id === buildingId &&
      building.status === "needs_input" &&
      building.latest_run_id
    )
      go(`/run/${building.latest_run_id}`);
  }, [building, buildingId]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (t.closest("input, textarea, [role=menu]")) return;
      if (e.key === "ArrowUp") step(1);
      else if (e.key === "ArrowDown") step(-1);
      else if (e.key === "Escape") fullBuilding();
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [step, fullBuilding]);

  if (!building || building.id !== buildingId)
    return (
      <div className="h-screen flex items-center justify-center text-ink-2">
        {error ? (
          <div className="text-center">
            <div className="text-ink font-medium">
              Could not open this building
            </div>
            <div className="mt-1">{error}</div>
            <a href="#/" className="inline-block mt-4 text-ink">
              Back to upload
            </a>
          </div>
        ) : (
          "Loading building…"
        )}
      </div>
    );

  const selected = building.floors.find((f) => f.id === selectedId) ?? null;
  const estimatedGeometry = building.floors.some(
    (f) => f.geometry_kind === "reconstructed",
  );
  const conflicts = building.summary.conflicts ?? [];

  return (
    <div className="h-screen flex bg-page overflow-hidden">
      <Sidebar />
      <main className="flex-1 min-w-0 flex">
        <div className="relative flex-1 min-w-0">
          <Suspense
            fallback={
              <div className="absolute inset-0 flex items-center justify-center text-ink-3">
                Preparing 3D view…
              </div>
            }
          >
            <BuildingScene />
          </Suspense>
          <div className="absolute left-4 top-4 flex flex-col gap-2 max-w-[420px] pointer-events-none">
            {estimatedGeometry && (
              <div className="self-start flex items-center gap-2 min-h-7 py-1 px-3 rounded-lg bg-white/95 border border-dashed border-[#bdb7ad] text-[12px] text-ink-2">
                {building.summary.base_source === "user"
                  ? "Floor count entered by you · heights and footprint are placeholders"
                  : `Estimated geometry: shapes are reconstructed from the ${({ mesh: "3D model", ifc: "IFC model", drawing: "drawings", photo: "photo" } as Record<string, string>)[building.summary.base_source ?? ""] ?? "sources"}, not measured`}
              </div>
            )}
            {conflicts.map((c, i) => (
              <div
                key={i}
                className="self-start px-3 py-1.5 rounded-lg bg-[#fbf3e6] border border-[#ecd8b5] text-[12px] text-[#7a5a22]"
              >
                {c}
              </div>
            ))}
            {error && (
              <div className="self-start px-3 py-1.5 rounded-lg bg-[#fbeae5] text-[12px] text-[#a2442a]">
                {error}
              </div>
            )}
          </div>
          <Toolbar />
          <div
            className="absolute right-4 bottom-4 text-[11.5px] text-ink-3 pointer-events-none"
            hidden={!!selected}
          >
            Drag to rotate · scroll to zoom · ↑ ↓ to move between floors
          </div>
        </div>
        {selected && <InfoPanel floor={selected} />}
      </main>
    </div>
  );
}
