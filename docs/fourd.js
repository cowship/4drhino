// 4D 회전, 관찰자, 투영, 단면 (src/fourd 의 Python 코드를 브라우저로 옮긴 것).
// three.js에 의존하지 않는다. 도형 데이터(꼭짓점, 모서리, 2차원 면)는
// scripts/make_live_shapes.py가 만든 shapes.json 을 쓴다.
//
// 행렬은 길이 16의 배열, 행 우선(m[r * 4 + c]). 점은 [x, y, z, w].
// 파이프라인 (fourd.scene.Scene.frame 과 같다):
//   관찰자 좌표 v = O^T * M * (p - pivot)
//     M: 도형 방향(회전 운동 포함), O: 관찰자 방향. 관찰자는 도형 중심(pivot)을 바라본다.
//   투영: 직교 (x, y, z, w) -> (x, y, z), 원근 (x, y, z) * d / (d - w)  (근접 평면에서 자름)
//   단면: 초평면 w = offset 으로 자른 3차원 다면체

export const PLANES = ['xy', 'xz', 'xw', 'yz', 'yw', 'zw'];
const AXIS = { x: 0, y: 1, z: 2, w: 3 };

// 색 (fourd.scene 과 같다)
export const NEAR_COLOR = [230, 70, 40];
export const FAR_COLOR = [40, 110, 230];
export const SECTION_COLOR = [30, 150, 90];

// ---------------------------------------------------------------- 행렬

export function identity() {
  return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
}

export function multiply(a, b) {
  const m = new Array(16);
  for (let r = 0; r < 4; r++) {
    for (let c = 0; c < 4; c++) {
      let s = 0;
      for (let k = 0; k < 4; k++) s += a[r * 4 + k] * b[k * 4 + c];
      m[r * 4 + c] = s;
    }
  }
  return m;
}

export function transpose(a) {
  const m = new Array(16);
  for (let r = 0; r < 4; r++) for (let c = 0; c < 4; c++) m[r * 4 + c] = a[c * 4 + r];
  return m;
}

function apply(m, v) {
  const out = [0, 0, 0, 0];
  for (let r = 0; r < 4; r++) {
    out[r] = m[r * 4] * v[0] + m[r * 4 + 1] * v[1] + m[r * 4 + 2] * v[2] + m[r * 4 + 3] * v[3];
  }
  return out;
}

/**
 * 좌표 평면 위의 이중 회전 (fourd.rotation.Rotation4D.coordinate_plane).
 * plane(예: 'xw')에서 angle1, 그 직교 평면에서 angle2만큼 돈다 (라디안).
 * 직교 평면의 기저 (v1, v2)는 det[u1 u2 v1 v2] = +1 이 되도록 잡는다 (Python과 같은 방향).
 */
export function planeRotation(plane, angle1, angle2 = 0) {
  if (typeof plane !== 'string' || plane.length !== 2 || !(plane[0] in AXIS) || !(plane[1] in AXIS)
      || plane[0] === plane[1]) {
    throw new Error(`Plane must be two different axes from 'xyzw', e.g. 'xw', not ${plane}`);
  }
  const a = AXIS[plane[0]], b = AXIS[plane[1]];
  const [c, d] = [0, 1, 2, 3].filter(i => i !== a && i !== b);
  // 순열 (a, b, c, d)의 부호 = det[e_a e_b e_c e_d]
  const perm = [a, b, c, d];
  let inversions = 0;
  for (let i = 0; i < 4; i++) for (let j = i + 1; j < 4; j++) if (perm[i] > perm[j]) inversions++;
  const sign = inversions % 2 === 0 ? 1 : -1;

  const m = identity();
  const c1 = Math.cos(angle1), s1 = Math.sin(angle1);
  m[a * 4 + a] = c1; m[a * 4 + b] = -s1;
  m[b * 4 + a] = s1; m[b * 4 + b] = c1;
  const c2 = Math.cos(angle2), s2 = Math.sin(angle2);
  m[c * 4 + c] = c2; m[c * 4 + d] = -sign * s2;
  m[d * 4 + c] = sign * s2; m[d * 4 + d] = c2;
  return m;
}

/** 평면별 각도 {xw: 0.5, ...} -> 회전 행렬. PLANES 순서로 적용 (fourd.rotation.plane_rotation_matrix) */
export function planeAngles(angles) {
  let m = identity();
  for (const plane of PLANES) {
    const angle = angles[plane] || 0;
    if (angle) m = multiply(planeRotation(plane, angle), m);
  }
  return m;
}

/** 열벡터를 Gram-Schmidt로 다시 정규직교화 (작은 회전을 계속 곱해 쌓인 오차 제거) */
export function orthonormalize(m) {
  const cols = [0, 1, 2, 3].map(c => [0, 1, 2, 3].map(r => m[r * 4 + c]));
  const basis = [];
  for (let col of cols) {
    for (const b of basis) {
      const dot = col[0] * b[0] + col[1] * b[1] + col[2] * b[2] + col[3] * b[3];
      col = col.map((x, k) => x - dot * b[k]);
    }
    const n = Math.hypot(...col);
    basis.push(col.map(x => x / n));
  }
  const out = new Array(16);
  for (let r = 0; r < 4; r++) for (let c = 0; c < 4; c++) out[r * 4 + c] = basis[c][r];
  return out;
}

// ---------------------------------------------------------------- 색

/** w 깊이 -> [r, g, b] (0~255 정수). 도형 중심 w = 0, 범위 +-radius (fourd.scene.Scene.color_at) */
export function depthColor(w, radius) {
  let s = radius > 0 ? (w + radius) / (2 * radius) : 0.5;
  s = Math.max(0, Math.min(1, s));
  return FAR_COLOR.map((f, k) => Math.round(f + (NEAR_COLOR[k] - f) * s));
}

// ---------------------------------------------------------------- 투영

function clipSegment(a, b, limit) {
  if (limit === null) return [a, b];
  const av = a[3] <= limit, bv = b[3] <= limit;
  if (av && bv) return [a, b];
  if (!av && !bv) return null;
  const t = (limit - a[3]) / (b[3] - a[3]);
  const cut = [0, 1, 2, 3].map(k => a[k] + t * (b[k] - a[k]));
  cut[3] = limit;
  return av ? [a, cut] : [cut, b];
}

function projector(options) {
  if (options.projection === 'perspective') {
    const d = options.eyeDistance;
    if (!(d > 0) || !(options.near > 0)) throw new Error('eyeDistance and near must be positive.');
    return {
      limit: d - options.near,
      project: v => { const s = d / (d - v[3]); return [v[0] * s, v[1] * s, v[2] * s]; },
    };
  }
  return { limit: null, project: v => [v[0], v[1], v[2]] };
}

// ---------------------------------------------------------------- 단면

const _sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2], a[3] - b[3]];
const _norm = a => Math.hypot(a[0], a[1], a[2], a[3]);

function makeKey(merge) {
  return p => `${Math.round(p[0] / merge)},${Math.round(p[1] / merge)},${Math.round(p[2] / merge)}`;
}

/**
 * 관찰자 좌표의 꼭짓점들을 초평면 w = offset 으로 자른 결과 (fourd.section.section_polytope).
 * faces가 비어 있으면 모서리와의 교점만 돌려준다.
 * 반환: { segments: [[p, q], ...], points: [p, ...] }   (p = [x, y, z])
 */
export function sectionPolytope(vertices, edges, faces, offset) {
  if (!vertices.length) return { segments: [], points: [] };
  const n = vertices.length;
  const center = [0, 1, 2, 3].map(k => vertices.reduce((s, v) => s + v[k], 0) / n);
  const scale = Math.max(1e-12, ...vertices.map(v => _norm(_sub(v, center))));
  const tol = 1e-9 * scale;
  const key = makeKey(1e-7 * scale);

  const d = vertices.map(v => {
    const value = v[3] - offset;
    return Math.abs(value) <= tol ? 0 : value;
  });
  const crossing = (i, j) => {
    const t = d[i] / (d[i] - d[j]);
    const a = vertices[i], b = vertices[j];
    return [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), a[2] + t * (b[2] - a[2])];
  };
  const onPlane = i => [vertices[i][0], vertices[i][1], vertices[i][2]];

  const points = new Map();
  for (let i = 0; i < n; i++) {
    if (d[i] === 0) { const p = onPlane(i); const k = key(p); if (!points.has(k)) points.set(k, p); }
  }
  for (const [i, j] of edges) {
    if (d[i] * d[j] < 0) { const p = crossing(i, j); const k = key(p); if (!points.has(k)) points.set(k, p); }
  }

  const segments = new Map();
  const addSegment = (p, q) => {
    const kp = key(p), kq = key(q);
    if (kp === kq) return;
    const k = kp < kq ? `${kp}|${kq}` : `${kq}|${kp}`;
    if (!segments.has(k)) segments.set(k, [p, q]);
  };

  for (const face of faces) {
    const m = face.length;
    if (face.every(i => d[i] === 0)) {
      for (let k = 0; k < m; k++) addSegment(onPlane(face[k]), onPlane(face[(k + 1) % m]));
      continue;
    }
    const found = new Map();
    for (let k = 0; k < m; k++) {
      const i = face[k], j = face[(k + 1) % m];
      let p = null;
      if (d[i] === 0) p = onPlane(i);
      else if (d[i] * d[j] < 0) p = crossing(i, j);
      if (p) { const kk = key(p); if (!found.has(kk)) found.set(kk, p); }
    }
    const list = [...found.values()];
    if (list.length === 2) {
      addSegment(list[0], list[1]);
    } else if (list.length > 2) {
      // 수치 오차로 점이 더 생기면 가장 먼 두 점을 잇는다
      let best = null;
      for (let x = 0; x < list.length; x++) {
        for (let y = x + 1; y < list.length; y++) {
          const dist = (list[x][0] - list[y][0]) ** 2 + (list[x][1] - list[y][1]) ** 2 + (list[x][2] - list[y][2]) ** 2;
          if (!best || dist > best[0]) best = [dist, list[x], list[y]];
        }
      }
      addSegment(best[1], best[2]);
    }
  }
  return { segments: [...segments.values()], points: [...points.values()] };
}

// 3차원 구면의 wireframe: 경선 원과 위선 원 (fourd.shapes.sphere_wireframe)
export function sphereWireframe(center, radius, meridians = 4, parallels = 3, segments = 24) {
  const vertices = [], edges = [];
  const circle = (c, u, v, r) => {
    const start = vertices.length;
    for (let k = 0; k < segments; k++) {
      const a = 2 * Math.PI * k / segments, ca = Math.cos(a), sa = Math.sin(a);
      vertices.push([0, 1, 2].map(i => c[i] + r * (ca * u[i] + sa * v[i])));
    }
    for (let k = 0; k < segments; k++) edges.push([start + k, start + (k + 1) % segments]);
  };
  for (let m = 0; m < meridians; m++) {
    const a = Math.PI * m / meridians;
    circle(center, [Math.cos(a), Math.sin(a), 0], [0, 0, 1], radius);
  }
  for (let p = 1; p <= parallels; p++) {
    const theta = Math.PI * p / (parallels + 1);
    circle([center[0], center[1], center[2] + radius * Math.cos(theta)], [1, 0, 0], [0, 1, 0],
      radius * Math.sin(theta));
  }
  return { vertices, edges };
}

// ---------------------------------------------------------------- 프레임

/**
 * 한 프레임에 그릴 3D 선분과 점.
 *
 * shape:   shapes.json 의 도형 하나
 * options: {
 *   orientation: 도형 방향 행렬 M (기본: 단위),
 *   observer:    관찰자 방향 행렬 O (기본: 단위),
 *   display:     'projection' | 'section',
 *   section:     단면 위치 (도형 중심에서의 w 거리, 도형 단위),
 *   projection:  'orthographic' | 'perspective',
 *   eyeDistance, near: 원근 투영 (도형 단위),
 *   showVertices: 꼭짓점을 점으로 (기본 true)
 * }
 * 반환: { lines: [{ a, b, w }], points: [{ p, w }], display }
 *   a, b, p: [x, y, z] (도형 중심이 원점), w: 투영 전 깊이 (단면이면 null)
 */
export function computeFrame(shape, options = {}) {
  const M = options.orientation || identity();
  const O = options.observer || identity();
  const T = multiply(transpose(O), M);
  const pivot = shape.pivot;
  const view = shape.vertices.map(v => apply(T, _sub(v, pivot)));
  const showVertices = options.showVertices !== false;

  if (options.display === 'section') {
    const offset = options.section || 0;
    let result;
    if (shape.hypersphere) {
      const hs = shape.hypersphere;
      const c = apply(T, _sub(hs.center, pivot));
      const h = offset - c[3];
      if (Math.abs(h) > hs.radius) {
        result = { segments: [], points: [] };
      } else {
        const r = Math.sqrt(Math.max(0, hs.radius ** 2 - h ** 2));
        const c3 = [c[0], c[1], c[2]];
        if (r <= 1e-9 * hs.radius) {
          result = { segments: [], points: [c3] };
        } else {
          const wf = sphereWireframe(c3, r, hs.meridians, hs.parallels, hs.segments);
          result = { segments: wf.edges.map(([i, j]) => [wf.vertices[i], wf.vertices[j]]), points: [] };
        }
      }
    } else {
      result = sectionPolytope(view, shape.edges, shape.convex ? shape.faces : [], offset);
    }
    return {
      display: 'section',
      lines: result.segments.map(([a, b]) => ({ a, b, w: null })),
      points: showVertices ? result.points.map(p => ({ p, w: null })) : [],
    };
  }

  const proj = projector(options);
  const lines = [];
  for (const [i, j] of shape.edges) {
    const seg = clipSegment(view[i], view[j], proj.limit);
    if (!seg) continue;
    lines.push({ a: proj.project(seg[0]), b: proj.project(seg[1]), w: (seg[0][3] + seg[1][3]) / 2 });
  }
  const points = [];
  if (showVertices && shape.drawVertices) {
    for (const v of view) {
      if (proj.limit === null || v[3] <= proj.limit) points.push({ p: proj.project(v), w: v[3] });
    }
  }
  return { display: 'projection', lines, points };
}
