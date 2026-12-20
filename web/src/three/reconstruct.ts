import * as THREE from "three";

/** Architectural massing for a floor that has no source geometry: slab, glazing band, mullions, spandrel.
 *  Only the outline and height are used, so the drawing never claims more than the analysis found. */
export function buildReconstructed(
  outline: [number, number][],
  height: number,
  kind: string,
) {
  const shape = new THREE.Shape(
    outline.map(([x, z]) => new THREE.Vector2(x, -z)),
  );
  const slabT = Math.min(0.3, height * 0.1);
  const rot = new THREE.Matrix4().makeRotationX(-Math.PI / 2);

  const slab = new THREE.ExtrudeGeometry(shape, {
    depth: slabT,
    bevelEnabled: false,
  });
  slab.applyMatrix4(rot);

  const parts: {
    geometry: THREE.BufferGeometry;
    role: "slab" | "glass" | "frame" | "solid";
  }[] = [{ geometry: slab, role: "slab" }];

  const inset = insetOutline(outline, 0.35);
  const bandH = Math.max(0.5, height - slabT - (kind === "roof" ? 0 : 0.55));
  const inner = new THREE.Shape(
    inset.map(([x, z]) => new THREE.Vector2(x, -z)),
  );
  const band = new THREE.ExtrudeGeometry(inner, {
    depth: bandH,
    bevelEnabled: false,
  });
  band.applyMatrix4(rot);
  band.translate(0, slabT, 0);

  if (kind === "roof" || kind === "basement") {
    parts.push({ geometry: band, role: "solid" });
  } else {
    parts.push({ geometry: band, role: "glass" });
    // Mullions every ~1.8 m along the perimeter, plus a spandrel line at the top of the glazing.
    const mullions: THREE.BufferGeometry[] = [];
    for (let i = 0; i < inset.length; i++) {
      const [x0, z0] = inset[i];
      const [x1, z1] = inset[(i + 1) % inset.length];
      const len = Math.hypot(x1 - x0, z1 - z0);
      const n = Math.max(1, Math.round(len / 1.8));
      const angle = Math.atan2(z1 - z0, x1 - x0);
      for (let k = 0; k < n; k++) {
        const t = k / n;
        const m = new THREE.BoxGeometry(0.07, bandH, 0.12);
        m.rotateY(-angle);
        m.translate(x0 + (x1 - x0) * t, slabT + bandH / 2, z0 + (z1 - z0) * t);
        mullions.push(m);
      }
      const rail = new THREE.BoxGeometry(len, 0.08, 0.1);
      rail.rotateY(-angle);
      rail.translate((x0 + x1) / 2, slabT + bandH - 0.04, (z0 + z1) / 2);
      mullions.push(rail);
    }
    parts.push({ geometry: mergeGeometries(mullions), role: "frame" });
  }
  return parts;
}

/** Simple polygon offset: move each vertex inward along the bisector. Good enough for convex-ish outlines. */
function insetOutline(
  points: [number, number][],
  d: number,
): [number, number][] {
  const n = points.length;
  const area =
    points.reduce(
      (s, [x, z], i) =>
        s + x * points[(i + 1) % n][1] - points[(i + 1) % n][0] * z,
      0,
    ) / 2;
  const sign = area > 0 ? 1 : -1;
  return points.map(([x, z], i) => {
    const [px, pz] = points[(i - 1 + n) % n];
    const [nx, nz] = points[(i + 1) % n];
    const e1 = normalize(x - px, z - pz);
    const e2 = normalize(nx - x, nz - z);
    const n1 = [-e1[1] * sign, e1[0] * sign];
    const n2 = [-e2[1] * sign, e2[0] * sign];
    const b = normalize(n1[0] + n2[0], n1[1] + n2[1]);
    const cos = Math.max(0.3, b[0] * n1[0] + b[1] * n1[1]);
    return [x + (b[0] * d) / cos, z + (b[1] * d) / cos];
  });
}

function normalize(x: number, z: number): [number, number] {
  const l = Math.hypot(x, z) || 1;
  return [x / l, z / l];
}

function mergeGeometries(geoms: THREE.BufferGeometry[]) {
  const nonIndexed = geoms.map((g) => (g.index ? g.toNonIndexed() : g));
  const total = nonIndexed.reduce((s, g) => s + g.attributes.position.count, 0);
  const pos = new Float32Array(total * 3);
  const nor = new Float32Array(total * 3);
  let o = 0;
  for (const g of nonIndexed) {
    pos.set(g.attributes.position.array as Float32Array, o * 3);
    nor.set(g.attributes.normal.array as Float32Array, o * 3);
    o += g.attributes.position.count;
  }
  const out = new THREE.BufferGeometry();
  out.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  out.setAttribute("normal", new THREE.BufferAttribute(nor, 3));
  return out;
}
