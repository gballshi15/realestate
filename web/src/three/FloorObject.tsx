import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { useFrame } from "@react-three/fiber";
import { Html, useGLTF } from "@react-three/drei";
import type { PlacedFloor } from "./layout";
import { buildReconstructed } from "./reconstruct";
import { category } from "../categories";

const BRASS = new THREE.Color("#e2ad4a");
const BLACK = new THREE.Color("#000000");

export interface FloorVisualState {
  selected: boolean;
  hovered: boolean;
  ghost: boolean;
  showRooms?: boolean;
  inside?: boolean;
  colorByCategory: boolean;
  offset: number;
}

interface Props extends FloorVisualState {
  hidden?: boolean;
  placed: PlacedFloor;
  onSelect: () => void;
  onHover: (on: boolean) => void;
}

/** Apply selection/ghost/category styling to every material under a group. */
function useStyling(
  group: React.RefObject<THREE.Group | null>,
  s: FloorVisualState,
  catColor: string,
  version: number,
) {
  useEffect(() => {
    const tint = new THREE.Color(catColor);
    group.current?.traverse((o) => {
      const mesh = o as THREE.Mesh;
      if (!mesh.isMesh) return;
      const mats = (
        Array.isArray(mesh.material) ? mesh.material : [mesh.material]
      ) as THREE.MeshStandardMaterial[];
      for (const m of mats) {
        const base =
          m.userData.base ??
          (m.userData.base = {
            opacity: m.opacity,
            transparent: m.transparent,
            color: m.color?.clone(),
          });
        m.transparent = s.ghost || base.transparent;
        m.opacity = s.ghost ? 0.07 : base.opacity;
        m.depthWrite = !s.ghost;
        if (m.color && base.color) {
          m.color.copy(base.color);
          if (s.colorByCategory && catColor !== category("unassigned").color)
            m.color.lerp(tint, 0.65);
        }
        if ("emissive" in m) {
          m.emissive.copy(s.selected ? BRASS : s.hovered ? BRASS : BLACK);
          m.emissiveIntensity = s.selected
            ? s.inside
              ? 0.06 // looking inside: keep the floor's own materials readable
              : s.colorByCategory
                ? 0.22
                : 0.42
            : s.hovered
              ? 0.16
              : 0;
        }
        m.needsUpdate = true;
      }
    });
  }, [
    group,
    s.selected,
    s.hovered,
    s.ghost,
    s.inside,
    s.colorByCategory,
    catColor,
    version,
  ]);
}

function useOffset(group: React.RefObject<THREE.Group | null>, offset: number) {
  useFrame((_, dt) => {
    const g = group.current;
    if (!g) return;
    g.position.y = THREE.MathUtils.damp(g.position.y, offset, 7, dt);
  });
}

function SourceGeometry({
  url,
  onReady,
}: {
  url: string;
  onReady: () => void;
}) {
  const gltf = useGLTF(url);
  const scene = useMemo(() => {
    const s = gltf.scene.clone(true);
    s.traverse((o) => {
      const mesh = o as THREE.Mesh;
      if (mesh.isMesh) {
        const two = (m: THREE.Material) => {
          const c = m.clone() as THREE.MeshStandardMaterial;
          c.side = THREE.DoubleSide; // IFC and scanned meshes often have inconsistent winding
          c.shadowSide = THREE.FrontSide;
          // glTF defaults to fully metallic when an exporter leaves the factor out; architecture is not chrome.
          if (c.metalness === 1 && !c.metalnessMap) c.metalness = 0;
          if (c.roughness === 1 && !c.roughnessMap) c.roughness = 0.85;
          return c;
        };
        mesh.material = Array.isArray(mesh.material)
          ? mesh.material.map(two)
          : two(mesh.material);
        mesh.castShadow = true;
        mesh.receiveShadow = true;
      }
    });
    return s;
  }, [gltf]);
  useEffect(onReady, [scene, onReady]);
  return <primitive object={scene} />;
}

function Reconstructed({ placed }: { placed: PlacedFloor }) {
  const parts = useMemo(
    () => buildReconstructed(placed.outline, placed.height, placed.floor.kind),
    [placed.outline, placed.height, placed.floor.kind],
  );
  const estimated = placed.floor.state === "estimated";
  return (
    <group position={[0, placed.y, 0]}>
      {parts.map((p, i) => (
        <mesh key={i} geometry={p.geometry} castShadow receiveShadow>
          {p.role === "glass" ? (
            <meshStandardMaterial
              color="#b9c6cf"
              roughness={0.15}
              metalness={0.1}
              transparent
              opacity={estimated ? 0.45 : 0.72}
            />
          ) : p.role === "frame" ? (
            <meshStandardMaterial color="#eeece7" roughness={0.6} />
          ) : p.role === "solid" ? (
            <meshStandardMaterial
              color="#dcd8d0"
              roughness={0.9}
              transparent={estimated}
              opacity={estimated ? 0.6 : 1}
            />
          ) : (
            <meshStandardMaterial color="#f2f0eb" roughness={0.85} />
          )}
        </mesh>
      ))}
      {estimated && (
        <EstimatedEdge outline={placed.outline} height={placed.height} />
      )}
    </group>
  );
}

/** Dashed outline at the top and bottom of an estimated floor. */
function EstimatedEdge({
  outline,
  height,
}: {
  outline: [number, number][];
  height: number;
}) {
  const lines = useMemo(() => {
    return [0.02, height - 0.02].map((y) => {
      const pts = [...outline, outline[0]].map(
        ([x, z]) => new THREE.Vector3(x, y, z),
      );
      const g = new THREE.BufferGeometry().setFromPoints(pts);
      const l = new THREE.Line(
        g,
        new THREE.LineDashedMaterial({
          color: "#8a857c",
          dashSize: 0.6,
          gapSize: 0.4,
        }),
      );
      l.computeLineDistances();
      return l;
    });
  }, [outline, height]);
  return (
    <>
      {lines.map((l, i) => (
        <primitive key={i} object={l} />
      ))}
    </>
  );
}

export function FloorObject({
  placed,
  onSelect,
  onHover,
  hidden,
  ...s
}: Props) {
  const group = useRef<THREE.Group>(null);
  const cat = category(placed.floor.category);
  useOffset(group, s.offset);
  const [version, setVersion] = useState(0);
  const bump = useMemo(() => () => setVersion((v) => v + 1), []);
  useStyling(group, s, cat.color, version);
  const url = placed.floor.geometry_url;
  // three.js raycasting ignores `visible`, so hidden floors must opt out of pointer events themselves.
  const interactive = placed.floor.visible && !hidden && !s.ghost;

  const labelPos = useMemo(() => {
    const xs = placed.outline.map((p) => p[0]);
    return [Math.max(...xs) + 1.2, placed.y + placed.height / 2, 0] as [
      number,
      number,
      number,
    ];
  }, [placed]);

  return (
    <group
      ref={group}
      visible={placed.floor.visible && !hidden}
      onClick={(e) => {
        if (!interactive) return; // let hidden or ghosted floors pass the click through
        e.stopPropagation();
        if (e.delta > 4) return; // the end of a rotate drag, not a click
        onSelect();
      }}
      onPointerOver={(e) => {
        if (!interactive) return;
        e.stopPropagation();
        onHover(true);
      }}
      onPointerOut={() => onHover(false)}
    >
      {url ? (
        <SourceGeometry url={url} onReady={bump} />
      ) : (
        <Reconstructed placed={placed} />
      )}
      {s.hovered && !s.selected && !s.ghost && placed.floor.visible && (
        <Html
          position={labelPos}
          style={{ pointerEvents: "none" }}
          zIndexRange={[10, 0]}
        >
          <div className="flex items-center gap-2 whitespace-nowrap -translate-y-1/2">
            <span className="block w-6 h-px bg-ink-3" />
            <span className="h-6 px-2.5 flex items-center rounded-full bg-white/95 border border-line text-ink text-[12px] font-medium">
              {placed.floor.name}
            </span>
          </div>
        </Html>
      )}
      {s.selected &&
        s.showRooms &&
        placed.floor.visible &&
        placed.floor.rooms?.map((r) => (
          <Html
            key={r.name}
            position={[r.x, placed.y + 1.2, r.z]}
            center
            style={{ pointerEvents: "none" }}
            zIndexRange={[9, 0]}
          >
            <div className="whitespace-nowrap text-center leading-tight px-1.5 py-0.5 rounded bg-white/85 border border-line text-[11px]">
              <div className="font-medium text-ink">{r.name}</div>
              <div className="text-ink-3 font-mono text-[10px]">
                {r.area_m2} m²
              </div>
            </div>
          </Html>
        ))}
      {s.selected && placed.floor.visible && (
        <Html
          position={labelPos}
          style={{ pointerEvents: "none" }}
          zIndexRange={[10, 0]}
        >
          <div className="flex items-center gap-2 whitespace-nowrap -translate-y-1/2">
            <span className="block w-10 h-px bg-brass-dark" />
            <span className="h-7 px-3 flex items-center gap-1.5 rounded-full bg-ink text-white text-[12.5px] font-medium shadow">
              {placed.floor.name}
              <span className="text-white/60">· {cat.label}</span>
            </span>
          </div>
        </Html>
      )}
    </group>
  );
}
