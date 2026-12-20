import type { Floor } from "../api";
import { CATEGORIES } from "../categories";
import { useWorkspace } from "../store";
import { StateDot } from "./Sidebar";

const STATE_TEXT: Record<Floor["state"], string> = {
  detected: "Detected from the source",
  estimated: "Estimated, please check",
  confirmed: "Confirmed by you",
};

const METHOD_TEXT: Record<string, string> = {
  ifc_storey: "IFC storey",
  mesh_node_name: "Named level in 3D model",
  mesh_slab_histogram: "Floor slab found in 3D model",
  mesh_whole: "Whole 3D model",
  drawing_label: "Level label in drawing",
  vision: "Read by AI vision",
  user_entered: "Entered by you",
};

export function levelCode(f: Floor) {
  if (f.kind === "roof") return "R";
  if (f.kind === "ground") return "G";
  if (f.kind === "basement") return `B${Math.abs(f.level_index)}`;
  if (f.kind === "mezzanine") return "M";
  return String(f.level_index).padStart(2, "0");
}

function fmt(m: number | null, signed = false) {
  if (m == null) return "Unknown";
  return `${signed && m > 0 ? "+" : ""}${m.toFixed(2)} m`;
}

export function InfoPanel({ floor }: { floor: Floor }) {
  const {
    updateFloor,
    removeFloor,
    step,
    select,
    building,
    isolate,
    planView,
  } = useWorkspace();
  const files = new Map(building?.files.map((f) => [f.id, f.filename]));
  return (
    <aside
      aria-label={`${floor.name} details`}
      className="rise relative z-30 m-4 ml-0 w-[300px] shrink-0 bg-white border border-line rounded-xl shadow-[0_8px_30px_rgba(28,27,25,.06)] flex flex-col min-h-0"
    >
      <div className="px-5 pt-4 pb-3 flex items-start gap-2">
        <div className="flex-1 min-w-0">
          <div className="font-serif text-[64px] leading-[.9] text-ink">
            {levelCode(floor)}
          </div>
          <div className="mt-2 text-[16px] font-semibold truncate">
            {floor.name}
          </div>
          <div className="text-ink-2 text-[12px] mt-0.5">
            Level {floor.level_index} · {floor.kind}
          </div>
        </div>
        <div className="flex gap-1">
          <IconBtn
            label="Floor above"
            onClick={() => step(1)}
            d="M4 10l4-4 4 4"
          />
          <IconBtn
            label="Floor below"
            onClick={() => step(-1)}
            d="M4 6l4 4 4-4"
          />
          <IconBtn
            label="Close"
            onClick={() => select(null)}
            d="M4.5 4.5l7 7M11.5 4.5l-7 7"
          />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-5 pb-5">
        <Section title="Category">
          <div
            className="flex flex-wrap gap-1.5"
            role="radiogroup"
            aria-label="Category"
          >
            {CATEGORIES.map((c) => (
              <button
                key={c.id}
                type="button"
                role="radio"
                aria-checked={floor.category === c.id}
                onClick={() => updateFloor(floor.id, { category: c.id })}
                className={`flex items-center gap-1.5 h-[26px] px-2.5 rounded-full border text-[12px] ${
                  floor.category === c.id
                    ? "border-ink bg-ink text-white"
                    : "border-line bg-white text-ink-2 hover:border-[#cfcac1]"
                }`}
              >
                <span
                  className="w-1.5 h-1.5 rounded-full"
                  style={{ background: c.color }}
                />
                {c.label}
              </button>
            ))}
          </div>
        </Section>

        <Section title="Dimensions">
          <dl className="grid grid-cols-2 gap-y-1.5 m-0 text-[13px]">
            <dt className="text-ink-2">Elevation</dt>
            <dd className="m-0 font-mono text-right">
              {fmt(floor.elevation_m, true)}
            </dd>
            <dt className="text-ink-2">Floor height</dt>
            <dd className="m-0 font-mono text-right">{fmt(floor.height_m)}</dd>
            <dt className="text-ink-2">Geometry</dt>
            <dd className="m-0 text-right">
              {floor.geometry_kind === "source"
                ? "From your model"
                : "Reconstructed"}
            </dd>
          </dl>
        </Section>

        {floor.rooms?.length > 0 && (
          <Section title={`Rooms · ${floor.rooms.length}`}>
            {!isolate && (
              <button
                type="button"
                onClick={planView}
                className="mb-2.5 h-8 px-3 rounded-md bg-ink text-white border-0 text-[12.5px] font-medium"
              >
                Look inside
              </button>
            )}
            <ul className="m-0 p-0 list-none flex flex-col gap-1 text-[12.5px]">
              {floor.rooms.map((r) => (
                <li key={r.name} className="flex justify-between gap-2">
                  <span className="truncate">{r.name}</span>
                  <span className="font-mono text-ink-2 shrink-0">
                    {r.area_m2} m²
                  </span>
                </li>
              ))}
            </ul>
            <div className="mt-2 pt-2 border-t border-line-soft flex justify-between text-[12.5px]">
              <span className="text-ink-2">Total</span>
              <span className="font-mono">
                {floor.rooms.reduce((a, r) => a + r.area_m2, 0).toFixed(1)} m²
              </span>
            </div>
          </Section>
        )}

        <Section title="Detection">
          <div className="flex items-center gap-2">
            <StateDot state={floor.state} />
            <span>{STATE_TEXT[floor.state]}</span>
          </div>
          <div className="mt-2.5 flex items-center gap-2.5">
            <div className="flex-1 h-1 rounded-full bg-[#efede8] overflow-hidden">
              <div
                className="h-full bg-ink"
                style={{ width: `${Math.round(floor.confidence * 100)}%` }}
              />
            </div>
            <span className="font-mono text-[12px] text-ink-2">
              {Math.round(floor.confidence * 100)}%
            </span>
          </div>
          {floor.state === "estimated" && (
            <div className="flex gap-2 mt-3">
              <button
                type="button"
                onClick={() => updateFloor(floor.id, { state: "confirmed" })}
                className="h-8 px-3 rounded-md bg-ink text-white border-0 text-[12.5px] font-medium"
              >
                Confirm floor
              </button>
              <button
                type="button"
                onClick={() => removeFloor(floor.id)}
                className="h-8 px-3 rounded-md bg-white border border-line text-[12.5px]"
              >
                Remove
              </button>
            </div>
          )}
        </Section>

        <Section title="Sources">
          {floor.evidence.length === 0 && (
            <div className="text-ink-2">No source evidence recorded.</div>
          )}
          <ul className="m-0 p-0 list-none flex flex-col gap-2.5">
            {floor.evidence.map((e, i) => (
              <li key={i} className="text-[12.5px] leading-snug">
                <div className="font-medium">
                  {METHOD_TEXT[e.method] ?? e.method}
                </div>
                <div className="text-ink-2">
                  {e.source_file_id && files.get(e.source_file_id)
                    ? `${files.get(e.source_file_id)} · `
                    : ""}
                  {e.raw_label ? `“${e.raw_label}” · ` : ""}
                  {e.detail}
                </div>
              </li>
            ))}
          </ul>
        </Section>
      </div>
    </aside>
  );
}

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="pt-4 mt-1 border-t border-line-soft first:border-t-0">
      <h3 className="m-0 mb-2.5 text-ink-3 text-[11px] font-normal tracking-[.06em] uppercase">
        {title}
      </h3>
      {children}
    </section>
  );
}

function IconBtn({
  label,
  onClick,
  d,
}: {
  label: string;
  onClick: () => void;
  d: string;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      className="w-7 h-7 rounded-md border-0 bg-transparent text-ink-2 hover:bg-hover flex items-center justify-center"
    >
      <svg
        width="14"
        height="14"
        viewBox="0 0 16 16"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        aria-hidden="true"
      >
        <path d={d} />
      </svg>
    </button>
  );
}
