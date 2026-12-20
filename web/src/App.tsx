import { useEffect, useState } from "react";
import Upload from "./screens/Upload";
import Processing from "./screens/Processing";
import Workspace from "./screens/Workspace";

function useHash() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const on = () => setHash(window.location.hash);
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return hash;
}

export function go(path: string) {
  window.location.hash = path;
}

export default function App() {
  const hash = useHash();
  const run = hash.match(/^#\/run\/(\w+)/);
  const building = hash.match(/^#\/b\/(\w+)/);
  if (run) return <Processing runId={run[1]} />;
  if (building) return <Workspace buildingId={building[1]} />;
  return <Upload />;
}
