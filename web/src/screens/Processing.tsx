import { useEffect, useMemo, useState } from "react";
import { api, type Building, type RunEvent } from "../api";
import { go } from "../App";
import { Logo } from "../components/Logo";
import { ManualFloors } from "../components/ManualFloors";

type Stage = [string, string];

export default function Processing({ runId }: { runId: string }) {
  const [stages, setStages] = useState<Stage[]>([]);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [status, setStatus] = useState<
    "running" | "done" | "failed" | "needs_input"
  >("running");
  const [building, setBuilding] = useState<Building | null>(null);
  const [buildingId, setBuildingId] = useState<string | null>(null);
  const [decided, setDecided] = useState<Record<string, "keep" | "remove">>({});

  useEffect(() => {
    fetch(`/api/runs/${runId}`)
      .then((r) => r.json())
      .then((r) => setBuildingId(r.building_id))
      .catch(() => {});
    const es = new EventSource(`/api/runs/${runId}/events`);
    es.addEventListener("stages", (e) =>
      setStages(JSON.parse((e as MessageEvent).data)),
    );
    es.onmessage = (e) => setEvents((cur) => [...cur, JSON.parse(e.data)]);
    es.addEventListener("end", (e) => {
      setStatus(JSON.parse((e as MessageEvent).data).status);
      es.close();
    });
    es.onerror = () => {
      /* EventSource reconnects by itself; the server replays the log */
    };
    return () => es.close();
  }, [runId]);

  useEffect(() => {
    if (status !== "done" || !buildingId) return;
    api.building(buildingId).then((b) => {
      setBuilding(b);
      const review =
        b.summary.needs_review && b.floors.some((f) => f.state === "estimated");
      if (!review && !(b.summary.conflicts ?? []).length)
        setTimeout(() => go(`/b/${b.id}`), 900);
    });
  }, [status, buildingId]);

  const rows = useMemo(() => {
    const doneAt: Record<string, string> = {};
    const started = new Set<string>();
    const infos: Record<string, string[]> = {};
    const times: Record<string, [number, number]> = {};
    for (const e of events) {
      if (e.kind === "stage_start") {
        started.add(e.stage);
        times[e.stage] = [e.t, e.t];
      }
      if (e.kind === "stage_done") {
        doneAt[e.stage] = e.message;
        if (times[e.stage]) times[e.stage][1] = e.t;
      }
      if (e.kind === "info") (infos[e.stage] ??= []).push(e.message);
    }
    return stages.map(([id, title]) => ({
      id,
      title,
      done: id in doneAt,
      active: started.has(id) && !(id in doneAt),
      summary: doneAt[id],
      infos: infos[id] ?? [],
      secs:
        times[id] && id in doneAt
          ? Math.max(0.1, times[id][1] - times[id][0])
          : null,
    }));
  }, [events, stages]);

  const doneCount = rows.filter((r) => r.done).length;
  const error = events.find((e) => e.kind === "error")?.message;
  const estimated =
    building?.floors.filter((f) => f.state === "estimated") ?? [];
  const conflicts = building?.summary.conflicts ?? [];
  const reviewing =
    status === "done" &&
    building &&
    (estimated.length > 0 || conflicts.length > 0);

  const finish = async () => {
    if (!building) return;
    await Promise.all(
      estimated.map((f) =>
        (decided[f.id] ?? "keep") === "remove"
          ? api.deleteFloor(f.id)
          : api.patchFloor(f.id, { state: "confirmed" }),
      ),
    );
    go(`/b/${building.id}`);
  };

  return (
    <div className="min-h-full flex flex-col">
      <header className="flex items-center justify-between px-7 py-5">
        <Logo />
      </header>
      <main className="flex-1 flex justify-center px-6 pt-8 pb-16">
        <div className="w-full max-w-[620px] flex flex-col gap-7">
          <div>
            <div className="text-ink-3 text-[12px]">
              {building?.name ?? "Your building"}
            </div>
            <h1 className="mt-2 mb-0 font-serif font-normal text-[44px] leading-[1.1]">
              {status === "failed"
                ? "We couldn’t read this building."
                : status === "needs_input"
                  ? "No floors found in these files."
                  : status === "done" && building
                    ? `${building.floors.length} levels found.`
                    : "Reading your building…"}
            </h1>
          </div>

          <div
            className="relative h-0.5 bg-line rounded overflow-hidden"
            aria-hidden="true"
          >
            <div
              className="absolute inset-y-0 left-0 bg-ink transition-[width] duration-500"
              style={{
                width: `${(doneCount / Math.max(rows.length, 1)) * 100}%`,
              }}
            />
            {status === "running" && (
              <div className="sweep absolute inset-y-0 left-0 w-2/5 bg-gradient-to-r from-transparent via-brass to-transparent" />
            )}
          </div>

          <ol className="m-0 p-0 list-none" aria-live="polite">
            {rows.map((r) => (
              <li
                key={r.id}
                className={`flex gap-3.5 py-3.5 border-b border-[#eceae5] ${!r.done && !r.active ? "opacity-60" : ""}`}
              >
                <div
                  className={`w-[22px] h-[22px] shrink-0 rounded-full flex items-center justify-center box-border ${
                    r.done
                      ? "bg-ink"
                      : r.active
                        ? "border-[1.5px] border-brass bg-[#fbf3e2]"
                        : "border-[1.5px] border-[#d6d2ca]"
                  }`}
                >
                  {r.done && (
                    <svg
                      width="11"
                      height="11"
                      viewBox="0 0 10 10"
                      aria-hidden="true"
                    >
                      <path
                        d="M1.5 5.2l2.3 2.3 4.7-5"
                        fill="none"
                        stroke="#fff"
                        strokeWidth="1.6"
                      />
                    </svg>
                  )}
                </div>
                <div className="flex-1 min-w-0">
                  <div
                    className={`text-[14px] ${r.active ? "font-semibold" : "font-medium"}`}
                  >
                    {r.title}
                  </div>
                  <div className="text-ink-2 mt-1 leading-normal">
                    {r.done
                      ? r.summary
                      : r.active
                        ? (r.infos.at(-1) ?? "Working…")
                        : "Waiting"}
                  </div>
                  {r.done && r.infos.length > 0 && (
                    <ul className="m-0 mt-1.5 p-0 list-none text-ink-3 text-[12px] leading-relaxed">
                      {r.infos.slice(0, 6).map((m, i) => (
                        <li key={i} className="rise">
                          {m}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                <div className="text-ink-3 font-mono text-[11px] pt-0.5 tabular">
                  {r.secs ? `${r.secs.toFixed(1)} s` : ""}
                </div>
              </li>
            ))}
          </ol>

          {status === "needs_input" && buildingId && (
            <ManualFloors
              buildingId={buildingId}
              reason={
                events.find((e) => e.kind === "needs_input")?.message ??
                "None of the files could be read."
              }
            />
          )}

          {status === "failed" && (
            <div className="bg-white border border-line rounded-2xl p-5 flex flex-col gap-3">
              <div className="text-ink-2 leading-normal">
                {error ?? "The analysis stopped."}
              </div>
              <a
                href="#/"
                className="self-start h-9 px-4 flex items-center rounded-lg bg-ink text-white no-underline"
              >
                Try other files
              </a>
            </div>
          )}

          {reviewing && (
            <div className="rise bg-white border border-line rounded-2xl p-5 flex flex-col gap-4">
              <div className="flex gap-3">
                <svg
                  width="18"
                  height="18"
                  viewBox="0 0 18 18"
                  aria-hidden="true"
                  className="shrink-0 mt-px"
                >
                  <circle
                    cx="9"
                    cy="9"
                    r="7.5"
                    fill="none"
                    stroke="#b8862e"
                    strokeWidth="1.3"
                  />
                  <path
                    d="M9 5v5M9 12.5v.5"
                    stroke="#b8862e"
                    strokeWidth="1.5"
                  />
                </svg>
                <div>
                  <div className="font-semibold text-[14px]">
                    {estimated.length
                      ? `${estimated.length === 1 ? "One level needs" : `${estimated.length} levels need`} your eye`
                      : "Sources disagree"}
                  </div>
                  {conflicts.map((c) => (
                    <p key={c} className="text-ink-2 mt-1 mb-0 leading-normal">
                      {c}
                    </p>
                  ))}
                </div>
              </div>
              {estimated.length > 0 && (
                <ul className="m-0 p-0 list-none flex flex-col gap-2">
                  {estimated.map((f) => (
                    <li
                      key={f.id}
                      className="flex items-center gap-3 flex-wrap"
                    >
                      <div className="flex-1 min-w-[200px]">
                        <div className="font-medium">
                          {f.name}{" "}
                          <span className="text-ink-3 font-normal">
                            · estimated, {Math.round(f.confidence * 100)}%
                          </span>
                        </div>
                        <div className="text-ink-2 text-[12px]">
                          {f.evidence[0]?.detail}
                        </div>
                      </div>
                      <div
                        className="flex bg-page border border-line rounded-lg p-0.5"
                        role="group"
                        aria-label={`Keep or remove ${f.name}`}
                      >
                        {(["keep", "remove"] as const).map((d) => (
                          <button
                            key={d}
                            type="button"
                            aria-pressed={(decided[f.id] ?? "keep") === d}
                            onClick={() =>
                              setDecided((cur) => ({ ...cur, [f.id]: d }))
                            }
                            className={`h-7 px-3 rounded-md border-0 text-[12px] ${(decided[f.id] ?? "keep") === d ? "bg-ink text-white" : "bg-transparent text-ink-2"}`}
                          >
                            {d === "keep" ? "Keep" : "Remove"}
                          </button>
                        ))}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
              <button
                type="button"
                onClick={finish}
                className="self-end h-9 px-4 rounded-lg bg-ink text-white border-0 font-medium"
              >
                Open building
              </button>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
