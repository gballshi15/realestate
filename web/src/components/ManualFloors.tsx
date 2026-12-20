import { useState } from "react";
import { api } from "../api";
import { go } from "../App";
import { useWorkspace } from "../store";

/** Shown when no file could be read: the user types the floor count instead. */
export function ManualFloors({
  buildingId,
  reason,
}: {
  buildingId: string;
  reason: string;
}) {
  const [above, setAbove] = useState(10);
  const [basements, setBasements] = useState(0);
  const [roof, setRoof] = useState(true);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const b = await api.manualFloors(buildingId, {
        floors_above: above,
        basements,
        roof,
      });
      // Replace any copy the workspace still holds from before, or it would bounce back here.
      useWorkspace.setState({ building: b, selectedId: null });
      go(`/b/${buildingId}`);
    } catch (x) {
      setErr((x as Error).message);
      setBusy(false);
    }
  };

  const num = (
    label: string,
    hint: string,
    value: number,
    set: (n: number) => void,
    min: number,
    max: number,
  ) => (
    <label className="flex-1 flex flex-col gap-1.5">
      <span className="font-medium">{label}</span>
      <input
        type="number"
        inputMode="numeric"
        min={min}
        max={max}
        value={value}
        onChange={(e) =>
          set(Math.max(min, Math.min(max, Number(e.target.value) || min)))
        }
        className="h-10 px-3 rounded-lg border border-line bg-white font-mono text-[15px] outline-none focus:border-ink"
      />
      <span className="text-ink-3 text-[12px]">{hint}</span>
    </label>
  );

  return (
    <form
      onSubmit={submit}
      className="rise bg-white border border-line rounded-2xl p-5 flex flex-col gap-4"
    >
      <div>
        <div className="font-semibold text-[14px]">
          How many floors does it have?
        </div>
        <div className="text-ink-2 leading-normal mt-1">{reason}</div>
      </div>
      <div className="flex gap-4">
        {num(
          "Floors above ground",
          "Count the ground floor",
          above,
          setAbove,
          1,
          200,
        )}
        {num(
          "Basements",
          "Levels below ground",
          basements,
          setBasements,
          0,
          20,
        )}
      </div>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={roof}
          onChange={(e) => setRoof(e.target.checked)}
        />
        Add a roof level
      </label>
      <div className="text-ink-3 text-[12px] leading-snug">
        The floors are marked as entered by you. Their heights and footprint are
        placeholders, drawn as estimated geometry, until you add a 3D model, a
        drawing or a photo the AI can read.
      </div>
      {err && (
        <div role="alert" className="text-[#a2442a]">
          {err}
        </div>
      )}
      <div className="flex gap-2">
        <button
          type="submit"
          disabled={busy}
          className="h-9 px-4 rounded-lg bg-ink text-white border-0 font-medium disabled:opacity-60"
        >
          {busy
            ? "Creating floors…"
            : `Create ${above + basements + (roof ? 1 : 0)} levels`}
        </button>
        <a
          href="#/"
          className="h-9 px-4 flex items-center rounded-lg border border-line text-ink no-underline"
        >
          Upload other files
        </a>
      </div>
    </form>
  );
}
