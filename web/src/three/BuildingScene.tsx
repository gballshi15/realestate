import { Suspense, useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { Canvas } from "@react-three/fiber";
import { CameraControls, ContactShadows } from "@react-three/drei";
import { useWorkspace } from "../store";
import { FloorObject } from "./FloorObject";
import { explodeGap, placeFloors, type PlacedFloor } from "./layout";

function bounds(placed: PlacedFloor[], offsets: number[]) {
  const box = new THREE.Box3();
  placed.forEach((p, i) => {
    if (!p.floor.visible) return;
    for (const [x, z] of p.outline) {
      box.expandByPoint(new THREE.Vector3(x, p.y + offsets[i], z));
      box.expandByPoint(new THREE.Vector3(x, p.y + p.height + offsets[i], z));
    }
  });
  if (box.isEmpty())
    box.set(new THREE.Vector3(-10, 0, -10), new THREE.Vector3(10, 10, 10));
  return box;
}

function Scene() {
  const building = useWorkspace((s) => s.building);
  const { selectedId, hoveredId, isolate, exploded, colorByCategory, camera } =
    useWorkspace();
  const select = useWorkspace((s) => s.select);
  const hover = useWorkspace((s) => s.hover);
  const controls = useRef<React.ComponentRef<typeof CameraControls>>(null);

  const placed = useMemo(
    () => placeFloors(building?.floors ?? []),
    [building?.floors],
  );
  const gap = useMemo(() => explodeGap(placed), [placed]);
  const offsets = useMemo(
    () => placed.map((p) => (exploded ? p.order * gap : 0)),
    [placed, exploded, gap],
  );
  const box = useMemo(() => bounds(placed, offsets), [placed, offsets]);
  const ground =
    box.min.y > -0.5
      ? box.min.y
      : Math.min(
          0,
          ...placed.filter((p) => p.floor.kind !== "basement").map((p) => p.y),
        );

  const frame = (target: THREE.Box3, smooth = true) => {
    const c = controls.current;
    if (!c) return;
    const size = target.getSize(new THREE.Vector3());
    const center = target.getCenter(new THREE.Vector3());
    // Fit the bounding sphere inside the 35° view with some margin; the direction vector is about 1.35 long.
    const radius = size.length() / 2;
    const r =
      (radius / Math.sin(THREE.MathUtils.degToRad(17.5)) / 1.35) * 1.05 + 2;
    c.setLookAt(
      center.x + r * 0.85,
      center.y + r * 0.45,
      center.z + r * 0.95,
      center.x,
      center.y,
      center.z,
      smooth,
    );
  };

  const planView = () => {
    const c = controls.current;
    if (!c) return;
    const i = placed.findIndex((p) => p.floor.id === selectedId);
    const target = i >= 0 ? bounds([placed[i]], [offsets[i]]) : box;
    const size = target.getSize(new THREE.Vector3());
    const center = target.getCenter(new THREE.Vector3());
    const r =
      (Math.max(size.x, size.z) /
        2 /
        Math.tan(THREE.MathUtils.degToRad(17.5))) *
        1.15 +
      2;
    // Straight down, with a hair of offset so the orbit has a defined up direction.
    c.setLookAt(
      center.x,
      target.max.y + r,
      center.z + 0.001,
      center.x,
      center.y,
      center.z,
      true,
    );
  };

  // First view, and re-frame when the explode state changes the building's size.
  const first = useRef(true);
  useEffect(() => {
    if (!placed.length) return;
    frame(box, !first.current);
    first.current = false;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [placed.length, exploded]);

  useEffect(() => {
    const c = controls.current;
    if (!c || camera.n === 0) return;
    if (camera.kind === "zoomIn") c.dolly(c.distance * 0.25, true);
    else if (camera.kind === "zoomOut") c.dolly(-c.distance * 0.33, true);
    else if (camera.kind === "plan") planView();
    else frame(box);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [camera]);

  // Selecting a floor in isolate mode brings it into view.
  const wasIsolated = useRef(false);
  useEffect(() => {
    if (!isolate) {
      if (wasIsolated.current) frame(box);
      wasIsolated.current = false;
      return;
    }
    wasIsolated.current = true;
    if (!selectedId) return;
    if (camera.kind === "plan") return planView();
    const i = placed.findIndex((p) => p.floor.id === selectedId);
    if (i < 0) return;
    frame(bounds([placed[i]], [offsets[i]]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isolate, selectedId]);

  const plan = camera.kind === "plan";
  const selected = placed.find((p) => p.floor.id === selectedId);

  return (
    <>
      <color attach="background" args={["#f7f7f5"]} />
      <hemisphereLight args={["#ffffff", "#d9d4ca", 1.1]} />
      <directionalLight
        position={[60, 90, 40]}
        intensity={1.6}
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-bias={-0.0004}
        shadow-normalBias={0.04}
        shadow-camera-left={-80}
        shadow-camera-right={80}
        shadow-camera-top={80}
        shadow-camera-bottom={-80}
      />
      <directionalLight position={[-40, 30, -60]} intensity={0.35} />
      <CameraControls
        ref={controls}
        makeDefault
        minDistance={4}
        maxDistance={600}
        maxPolarAngle={Math.PI * 0.495}
      />
      <group onPointerMissed={() => select(null)}>
        <Suspense fallback={null}>
          {placed.map((p, i) => (
            <FloorObject
              key={p.floor.id}
              placed={p}
              offset={offsets[i]}
              selected={selectedId === p.floor.id}
              hovered={hoveredId === p.floor.id}
              ghost={isolate && !!selectedId && selectedId !== p.floor.id}
              showRooms={isolate && plan}
              inside={isolate}
              // In plan view the floors above the isolated one would sit between camera and plan.
              hidden={plan && isolate && !!selected && p.order > selected.order}
              colorByCategory={colorByCategory}
              onSelect={() => select(p.floor.id)}
              onHover={(on) => hover(on ? p.floor.id : null)}
            />
          ))}
        </Suspense>
      </group>
      <ContactShadows
        position={[0, ground - 0.02, 0]}
        scale={Math.max(80, box.getSize(new THREE.Vector3()).x * 3)}
        opacity={0.35}
        blur={2.4}
        far={40}
      />
      <mesh
        rotation-x={-Math.PI / 2}
        position={[0, ground - 0.04, 0]}
        receiveShadow
      >
        <circleGeometry
          args={[Math.max(60, box.getSize(new THREE.Vector3()).x * 2.2), 64]}
        />
        <meshStandardMaterial
          color="#efede8"
          roughness={1}
          transparent
          opacity={0.82}
          depthWrite={false}
        />
      </mesh>
    </>
  );
}

export default function BuildingScene() {
  return (
    <Canvas
      shadows
      dpr={[1, 2]}
      camera={{ position: [60, 40, 60], fov: 35, near: 0.1, far: 3000 }}
      gl={{ antialias: true }}
    >
      <Scene />
    </Canvas>
  );
}
