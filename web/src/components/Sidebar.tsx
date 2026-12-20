import { useEffect, useRef, useState } from "react";
import type { Floor } from "../api";
import { CATEGORIES, category } from "../categories";
import { useWorkspace } from "../store";
import { api } from "../api";
import { ACCEPT } from "../accept";
import { go } from "../App";

export function StateDot({ state }: { state: Floor["state"] }) {
  if (state === "confirmed")
    return (
      <svg
        width="9"
        height="9"
        viewBox="0 0 10 10"
        aria-label="Confirmed"
        role="img"
        className="shrink-0"
      >
        <path
          d="M1.5 5.2l2.3 2.3 4.7-5"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.7"
        />
      </svg>
    );
  return (
    <span
      role="img"
      aria-label={state === "detected" ? "Detected" : "Estimated"}
      className={`block w-[7px] h-[7px] shrink-0 rounded-full box-border ${state === "detected" ? "bg-ink" : "border-[1.3px] border-ink-2"}`}
    />
  );
}

export function CategoryMenu({
  floor,
  onClose,
}: {
  floor: Floor;
  onClose: () => void;
}) {
  const update = useWorkspace((s) => s.updateFloor);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const first =
      ref.current?.querySelector<HTMLButtonElement>('[aria-checked="true"]') ??
      ref.current?.querySelector("button");
    first?.focus();
    const away = (e: MouseEvent) =>
      !ref.current?.contains(e.target as Node) && onClose();
    window.addEventListener("mousedown", away);
    return () => window.removeEventListener("mousedown", away);
  }, [onClose]);
  return (
    <div
      ref={ref}
      role="menu"
      aria-label={`Category for ${floor.name}`}
      onKeyDown={(e) => {
        const items = Array.from(
          ref.current?.querySelectorAll<HTMLButtonElement>("button") ?? [],
        );
        const i = items.indexOf(document.activeElement as HTMLButtonElement);
        if (e.key === "ArrowDown") items[(i + 1) % items.length]?.focus();
        else if (e.key === "ArrowUp")
          items[(i - 1 + items.length) % items.length]?.focus();
        else if (e.key === "Escape") onClose();
        else if (e.key.length === 1)
          items
            .find((b) =>
              b.textContent?.toLowerCase().startsWith(e.key.toLowerCase()),
            )
            ?.focus();
        else return;
        e.preventDefault();
        e.stopPropagation();
      }}
      className="rise absolute right-1.5 top-[34px] z-20 w-[180px] bg-white border border-line rounded-[10px] shadow-[0_8px_24px_rgba(28,27,25,.10)] p-[5px]"
    >
      {CATEGORIES.map((c) => (
        <button
          key={c.id}
          type="button"
          role="menuitemradio"
          aria-checked={floor.category === c.id}
          onClick={() => {
            update(floor.id, { category: c.id });
            onClose();
          }}
          className="flex items-center gap-2 w-full h-[30px] border-0 bg-transparent rounded-md px-2 text-[12.5px] text-left hover:bg-hover focus:bg-hover outline-none"
        >
          <span
            className="w-[7px] h-[7px] rounded-full"
            style={{ background: c.color }}
          />
          <span className="flex-1">{c.label}</span>
          {floor.category === c.id && (
            <span className="text-brass-dark text-[12px]">✓</span>
          )}
        </button>
      ))}
    </div>
  );
}

function FloorRow({ floor }: { floor: Floor }) {
  const { selectedId, hoveredId, select, hover, updateFloor } = useWorkspace();
  const [menu, setMenu] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(floor.name);
  const cat = category(floor.category);
  const selected = selectedId === floor.id;
  const row = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (selected) row.current?.scrollIntoView({ block: "nearest" });
  }, [selected]);

  const commit = () => {
    setEditing(false);
    if (draft.trim() && draft.trim() !== floor.name)
      updateFloor(floor.id, { name: draft.trim() });
    else setDraft(floor.name);
  };

  return (
    <div
      ref={row}
      onMouseEnter={() => hover(floor.id)}
      onMouseLeave={() => hover(null)}
      className={`relative flex items-center gap-1.5 h-[34px] pl-1.5 pr-2 rounded-md ${
        selected ? "bg-selected" : hoveredId === floor.id ? "bg-[#f6f4f0]" : ""
      }`}
    >
      <button
        type="button"
        aria-label={floor.visible ? `Hide ${floor.name}` : `Show ${floor.name}`}
        aria-pressed={!floor.visible}
        onClick={() => updateFloor(floor.id, { visible: !floor.visible })}
        className={`w-[26px] h-[26px] border-0 bg-transparent rounded flex items-center justify-center hover:bg-hover ${floor.visible ? "text-ink-2" : "text-[#b5b1aa]"}`}
      >
        <svg
          width="15"
          height="15"
          viewBox="0 0 16 16"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.3"
          aria-hidden="true"
        >
          <path d="M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8z" />
          <circle cx="8" cy="8" r="2" />
          {!floor.visible && <path d="M2.5 13.5l11-11" />}
        </svg>
      </button>
      <StateDot state={floor.state} />
      {editing ? (
        <input
          autoFocus
          aria-label="Floor name"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={commit}
          onKeyDown={(e) => {
            if (e.key === "Enter") commit();
            if (e.key === "Escape") {
              setDraft(floor.name);
              setEditing(false);
            }
            e.stopPropagation();
          }}
          className="flex-1 min-w-0 font-medium border border-brass rounded px-1.5 py-1 outline-none bg-white"
        />
      ) : (
        <button
          type="button"
          onClick={() => select(selected ? null : floor.id)}
          onDoubleClick={() => {
            setDraft(floor.name);
            setEditing(true);
          }}
          onKeyDown={(e) => {
            if (e.key === "F2") {
              setDraft(floor.name);
              setEditing(true);
            }
          }}
          title="Double-click or F2 to rename"
          className={`flex-1 min-w-0 text-left border-0 bg-transparent px-0.5 h-[30px] truncate ${selected ? "font-semibold" : "font-medium"} ${
            floor.visible ? "" : "opacity-40"
          }`}
        >
          {floor.name}
        </button>
      )}
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={menu}
        aria-label={`Category: ${cat.label}. Change`}
        onClick={() => setMenu((m) => !m)}
        className={`flex items-center gap-[5px] h-[22px] px-[7px] rounded-full border text-[11.5px] text-[#4a4742] whitespace-nowrap hover:border-[#cfcac1] ${
          floor.category === "unassigned"
            ? "border-[#dad6cf] bg-transparent"
            : "border-[#eceae5] bg-[#f7f6f3]"
        }`}
      >
        <span
          className="w-1.5 h-1.5 rounded-full"
          style={{ background: cat.color }}
        />
        {cat.label}
      </button>
      {menu && <CategoryMenu floor={floor} onClose={() => setMenu(false)} />}
    </div>
  );
}

export function Sidebar() {
  const building = useWorkspace((s) => s.building)!;
  const rename = useWorkspace((s) => s.renameBuilding);
  const [name, setName] = useState(building.name);
  useEffect(() => setName(building.name), [building.name]);
  const floors = [...building.floors].sort(
    (a, b) => b.level_index - a.level_index,
  );
  const above = floors.filter(
    (f) => f.kind === "ground" || f.kind === "upper" || f.kind === "mezzanine",
  ).length;
  const below = floors.filter((f) => f.kind === "basement").length;
  const roof = floors.some((f) => f.kind === "roof");
  const estimated = floors.filter((f) => f.state === "estimated").length;

  return (
    <aside className="flex-[1_0_280px] max-w-[320px] box-border bg-white border-r border-line flex flex-col min-h-0">
      <div className="px-5 pt-5 pb-4 border-b border-line-soft">
        <div className="flex items-center gap-2 text-ink-2 text-[12px]">
          <a href="#/" className="text-ink font-semibold no-underline">
            Storey
          </a>
          <span>/</span>
          <span>Buildings</span>
        </div>
        <input
          aria-label="Building name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          onBlur={() =>
            name.trim() && name !== building.name && rename(name.trim())
          }
          onKeyDown={(e) =>
            e.key === "Enter" && (e.target as HTMLInputElement).blur()
          }
          className="block w-full mt-3.5 font-serif text-[30px] leading-[1.1] border-0 bg-transparent p-0 outline-none focus:underline decoration-line underline-offset-4"
        />
        <div className="text-ink-2 mt-1.5">
          {above} floor{above === 1 ? "" : "s"} above ground
          {below ? ` · ${below} basement${below === 1 ? "" : "s"}` : ""}
          {roof ? " · roof" : ""}
          {estimated ? ` · ${estimated} estimated` : ""}
        </div>
        <div className="flex gap-3 mt-3 text-ink-2 text-[12px]">
          <span className="flex items-center gap-1.5">
            <StateDot state="detected" />
            Detected
          </span>
          <span className="flex items-center gap-1.5">
            <StateDot state="estimated" />
            Estimated
          </span>
          <span className="flex items-center gap-1.5">
            <StateDot state="confirmed" />
            Confirmed
          </span>
        </div>
      </div>

      <div className="px-2 pt-3 pb-2 flex-1 overflow-y-auto">
        <div className="px-3 pb-2 text-ink-3 text-[11px] tracking-[.06em] uppercase">
          {building.summary.base_source === "user"
            ? "Floors · entered by you"
            : "Floors · detected automatically"}
        </div>
        {floors.map((f) => (
          <FloorRow key={f.id} floor={f} />
        ))}
      </div>

      <div className="px-5 pt-3.5 pb-5 border-t border-line-soft">
        <div className="flex flex-wrap items-center mb-2.5">
          <div className="flex-1 text-ink-3 text-[11px] tracking-[.06em] uppercase">
            Sources
          </div>
          <AddFiles buildingId={building.id} />
        </div>
        <ul className="m-0 p-0 list-none flex flex-col gap-2.5">
          {building.files.map((f) => (
            <li key={f.id} className="flex gap-2.5 items-start">
              <div className="w-7 h-7 shrink-0 rounded-md bg-[#f1efea] flex items-center justify-center font-mono text-[9px] text-[#4a4742] uppercase">
                {(f.detected_kind === "mesh"
                  ? f.filename.split(".").pop()
                  : f.detected_kind
                )?.slice(0, 4) ?? "?"}
              </div>
              <div className="min-w-0">
                <div className="font-medium truncate">{f.filename}</div>
                <div
                  className={`text-[12px] leading-snug ${f.status === "unavailable" || f.status === "failed" ? "text-[#a2442a]" : "text-ink-2"}`}
                >
                  {f.notes ?? f.status}
                </div>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </aside>
  );
}

function AddFiles({ buildingId }: { buildingId: string }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const upload = async (list: FileList | null) => {
    if (!list?.length) return;
    setBusy(true);
    setErr(null);
    try {
      const r = await api.addFiles(buildingId, Array.from(list));
      go(`/run/${r.run_id}`);
    } catch (e) {
      setErr((e as Error).message);
      setBusy(false);
    }
  };
  return (
    <>
      <input
        ref={input}
        type="file"
        multiple
        accept={ACCEPT}
        className="hidden"
        onChange={(e) => upload(e.target.files)}
      />
      <button
        type="button"
        disabled={busy}
        title={
          err ??
          "Add more files of this building and analyse again. Your names and categories are kept."
        }
        onClick={() => input.current?.click()}
        className={`h-6 px-2 rounded-md border-0 bg-transparent text-[12px] hover:bg-hover ${err ? "text-[#a2442a]" : "text-ink-2"}`}
      >
        {busy ? "Uploading…" : "+ Add files"}
      </button>
      {err && (
        <div
          role="alert"
          className="basis-full mt-1 text-[12px] leading-snug text-[#a2442a]"
        >
          {err}
        </div>
      )}
    </>
  );
}
