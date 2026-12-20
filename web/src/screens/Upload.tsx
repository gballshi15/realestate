import { ACCEPT } from "../accept";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { go } from "../App";
import { Logo, formatBytes } from "../components/Logo";

function hint(name: string) {
  const ext = name.split(".").pop()?.toLowerCase() ?? "";
  if (["jpg", "jpeg", "png", "webp", "heic"].includes(ext)) return "Image";
  if (ext === "pdf") return "PDF";
  if (["ifc", "ifczip"].includes(ext)) return "IFC model";
  if (["glb", "gltf", "obj"].includes(ext)) return "3D model";
  if (ext === "zip") return "Archive";
  return "File";
}

export default function Upload() {
  const [files, setFiles] = useState<File[]>([]);
  const [name, setName] = useState("");
  const [hot, setHot] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [vision, setVision] = useState<boolean | null>(null);
  const [recent, setRecent] = useState<
    { id: string; name: string; status: string; floors: number }[]
  >([]);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api
      .health()
      .then((h) => setVision(h.vision_configured))
      .catch(() => setVision(null));
    api
      .buildings()
      .then(setRecent)
      .catch(() => {});
  }, []);

  const add = (list: FileList | null) => {
    if (!list) return;
    setFiles((cur) => {
      const seen = new Set(cur.map((f) => f.name + f.size));
      return [
        ...cur,
        ...Array.from(list).filter((f) => !seen.has(f.name + f.size)),
      ];
    });
    setError(null);
  };

  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      const { run_id } = await api.create(files, name.trim() || undefined);
      go(`/run/${run_id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <div className="min-h-full flex flex-col">
      <header className="flex items-center justify-between px-7 py-5">
        <Logo />
      </header>
      <main className="flex-1 flex justify-center px-6 pt-10 pb-16">
        <div className="w-full max-w-[680px] flex flex-col gap-7">
          <div>
            <h1 className="m-0 font-serif font-normal text-[52px] leading-[1.05] tracking-[-0.01em]">
              Drop anything that
              <br />
              shows your building.
            </h1>
            <p className="mt-3.5 mb-0 text-ink-2 text-[15px] leading-relaxed max-w-[540px]">
              A photo, floor plans, a PDF drawing set or a 3D model. Add several
              files of the same building and they are read together. Floors are
              found for you.
            </p>
          </div>

          <div
            role="button"
            tabIndex={0}
            onClick={() => input.current?.click()}
            onKeyDown={(e) =>
              (e.key === "Enter" || e.key === " ") && input.current?.click()
            }
            onDragOver={(e) => {
              e.preventDefault();
              setHot(true);
            }}
            onDragLeave={() => setHot(false)}
            onDrop={(e) => {
              e.preventDefault();
              setHot(false);
              add(e.dataTransfer.files);
            }}
            className={`flex flex-col items-center justify-center gap-3 h-[220px] rounded-2xl border-[1.5px] border-dashed transition-colors outline-none focus-visible:border-ink ${
              hot
                ? "border-ink bg-white"
                : "border-[#cfcac1] bg-[#fbfaf8] hover:bg-white"
            }`}
          >
            <input
              ref={input}
              type="file"
              multiple
              accept={ACCEPT}
              className="hidden"
              onChange={(e) => add(e.target.files)}
            />
            <div className="w-11 h-11 rounded-xl bg-white border border-line flex items-center justify-center">
              <svg
                width="20"
                height="20"
                viewBox="0 0 20 20"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.4"
                aria-hidden="true"
              >
                <path d="M10 13V3.5M6 7.5l4-4 4 4M3.5 13v3.5h13V13" />
              </svg>
            </div>
            <div className="text-[15px] font-medium">
              Drop files here, or{" "}
              <span className="underline underline-offset-[3px]">browse</span>
            </div>
            <div className="flex gap-1.5 flex-wrap justify-center">
              {["Photo", "Floor plan", "PDF drawing set", "3D model"].map(
                (t) => (
                  <span
                    key={t}
                    className="h-6 px-2.5 flex items-center rounded-full bg-white border border-line text-[12px] text-[#4a4742]"
                  >
                    {t}
                  </span>
                ),
              )}
            </div>
            <div className="text-ink-3 font-mono text-[11px]">
              JPG · PNG · WEBP · PDF · IFC · GLB · GLTF · OBJ
            </div>
          </div>

          {files.length > 0 && (
            <ul className="m-0 p-0 list-none flex flex-col gap-2">
              {files.map((f) => (
                <li
                  key={f.name + f.size}
                  className="rise flex items-center gap-3 px-3 py-2.5 bg-white border border-line rounded-xl"
                >
                  <div className="w-10 h-10 rounded-lg bg-[#f2f0eb] flex items-center justify-center font-mono text-[10px] text-[#4a4742] uppercase">
                    {f.name.split(".").pop()?.slice(0, 4)}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="font-medium truncate">{f.name}</div>
                    <div className="text-ink-2 text-[12px] mt-0.5">
                      {formatBytes(f.size)} · {hint(f.name)}
                    </div>
                  </div>
                  <button
                    type="button"
                    aria-label={`Remove ${f.name}`}
                    onClick={() =>
                      setFiles((cur) => cur.filter((x) => x !== f))
                    }
                    className="w-7 h-7 rounded-md border-0 bg-transparent hover:bg-hover flex items-center justify-center"
                  >
                    <svg
                      width="12"
                      height="12"
                      viewBox="0 0 12 12"
                      fill="none"
                      stroke="#6b6862"
                      strokeWidth="1.4"
                      aria-hidden="true"
                    >
                      <path d="M3 3l6 6M9 3l-6 6" />
                    </svg>
                  </button>
                </li>
              ))}
            </ul>
          )}

          <div className="flex items-end gap-3 flex-wrap">
            <label className="flex-[1_1_260px] flex flex-col gap-1.5">
              <span className="text-ink-2 text-[12px]">
                Building name (optional)
              </span>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Named from your files if left empty"
                className="h-[42px] px-3 border border-line rounded-[10px] bg-white text-[14px] outline-none focus:border-ink"
              />
            </label>
            <button
              type="button"
              disabled={!files.length || busy}
              onClick={start}
              className="h-[42px] px-5 flex items-center gap-2 rounded-[10px] bg-ink text-white border-0 font-medium text-[14px] disabled:opacity-35 disabled:cursor-not-allowed hover:bg-black"
            >
              {busy ? "Uploading…" : "Analyse building"}
              <svg
                width="14"
                height="14"
                viewBox="0 0 14 14"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.5"
                aria-hidden="true"
              >
                <path d="M3 7h8M7.5 3.5L11 7l-3.5 3.5" />
              </svg>
            </button>
          </div>
          {error && <p className="m-0 text-[#a2442a]">{error}</p>}
          <p className="m-0 text-ink-3 text-[12px] leading-normal">
            The file type is recognised from its content, so there is nothing to
            choose.
            {vision === false &&
              " Reading photos and scanned drawings needs the AI service, which is not configured yet: IFC models, 3D models and PDFs with text work now."}
          </p>

          {recent.length > 0 && (
            <section className="mt-4">
              <h2 className="text-[11px] uppercase tracking-[.06em] text-ink-3 font-normal m-0 mb-2">
                Recent buildings
              </h2>
              <ul className="m-0 p-0 list-none border-t border-line-soft">
                {recent.slice(0, 6).map((b) => (
                  <li key={b.id} className="border-b border-line-soft">
                    <a
                      href={`#/b/${b.id}`}
                      className="flex items-center justify-between py-2.5 text-ink no-underline hover:bg-hover px-1 rounded"
                    >
                      <span className="font-medium">{b.name}</span>
                      <span className="text-ink-2 text-[12px]">
                        {b.status === "ready" ? `${b.floors} levels` : b.status}
                      </span>
                    </a>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </main>
    </div>
  );
}
