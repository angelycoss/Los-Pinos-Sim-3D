#!/usr/bin/env python3
"""
Convierte data/lp.gpkg (OpenStreetMap, Los Pinos) en la malla 3D que carga el juego:
  app/src/main/assets/map.bin         (mallas por trozos: x y z nx ny nz sombra)
  app/src/main/assets/footprints.json (contornos de edificios para colisiones)
Uso:  python3 tools/build_map.py data/holguin.gpkg   (necesita Python 3 y numpy)
El origen (0,0) es el centro del mapa; app/src/main/assets/meta.json guarda el punto de inicio del jugador.
Ejes: x = este, y = arriba, z = sur (el norte es -z). Origen = centro del mapa.
Altura del terreno: el mapa NO trae datos de altura -> el suelo es plano (y = 0).
"""
import json, math, os, re, sqlite3, struct, sys
import numpy as np

LAT0, LON0 = 20.89098, -75.81833
M_LAT = 110540.0
M_LON = 111320.0 * math.cos(math.radians(LAT0))
START_LL = (20.87863, -76.24403)   # (lat, lon) donde aparece el jugador
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "app", "src", "main", "assets")

def parse_gpkg(blob):
    flags = blob[3]
    if flags & 0x10: return None
    env = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(flags >> 1) & 7]
    return parse_wkb(blob, 8 + env)[0]

def parse_wkb(b, o):
    e = "<" if b[o] == 1 else ">"
    typ = struct.unpack_from(e + "I", b, o + 1)[0]; o += 5
    base, z = typ % 1000, typ // 1000
    dim = 2 + (1 if z in (1, 3) else 0) + (1 if z in (2, 3) else 0)
    if base == 1:
        x, y = struct.unpack_from(e + "dd", b, o); return (x, y), o + 8 * dim
    if base == 2:
        n = struct.unpack_from(e + "I", b, o)[0]; o += 4
        a = np.frombuffer(b, dtype=e + "f8", count=n * dim, offset=o).reshape(n, dim)[:, :2]
        return a, o + 8 * n * dim
    if base == 3:
        nr = struct.unpack_from(e + "I", b, o)[0]; o += 4; rings = []
        for _ in range(nr):
            n = struct.unpack_from(e + "I", b, o)[0]; o += 4
            a = np.frombuffer(b, dtype=e + "f8", count=n * dim, offset=o).reshape(n, dim)[:, :2]
            o += 8 * n * dim; rings.append(a)
        return rings, o
    if base in (4, 5, 6, 7):
        n = struct.unpack_from(e + "I", b, o)[0]; o += 4; parts = []
        for _ in range(n):
            g, o = parse_wkb(b, o); parts.append(g)
        return parts, o
    raise ValueError(typ)

def to_local(a):
    return [((lon - LON0) * M_LON, -(lat - LAT0) * M_LAT) for lon, lat in a]

def area2(p):
    return sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))

def triangulate(p):
    """Ear clipping. p = [(x,z)], devuelve lista de índices (triángulos)."""
    n = len(p)
    if n < 3: return []
    idx = list(range(n))
    if area2(p) < 0: idx.reverse()
    out = []
    def inside(a, b, c, q):
        def s(u, v, w): return (u[0]-w[0])*(v[1]-w[1])-(v[0]-w[0])*(u[1]-w[1])
        d1, d2, d3 = s(q, a, b), s(q, b, c), s(q, c, a)
        return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))
    guard = 0
    while len(idx) > 3 and guard < n * n + 10:
        guard += 1; clipped = False
        m = len(idx)
        for k in range(m):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % m]
            a, b, c = p[i0], p[i1], p[i2]
            if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]) <= 1e-9: continue
            if any(inside(a, b, c, p[j]) for j in idx if j not in (i0, i1, i2)): continue
            out += [i0, i1, i2]; idx.pop(k); clipped = True; break
        if not clipped:
            break
    if len(idx) >= 3:
        for k in range(1, len(idx) - 1): out += [idx[0], idx[k], idx[k + 1]]
    return out

class Mesh:
    def __init__(self): self.chunks = []; self.v = []; self.i = []
    def tri(self, a, b, c, n, sh):
        if len(self.v) + 3 > 65000: self.flush()
        base = len(self.v)
        for q in (a, b, c): self.v.append((q[0], q[1], q[2], n[0], n[1], n[2], sh))
        self.i += [base, base + 1, base + 2]
    def flush(self):
        if self.i: self.chunks.append((self.v, self.i))
        self.v = []; self.i = []
    def flat(self, poly, y, sh):
        t = triangulate(poly)
        for k in range(0, len(t), 3):
            a, b, c = poly[t[k]], poly[t[k+1]], poly[t[k+2]]
            self.tri((a[0], y, a[1]), (b[0], y, b[1]), (c[0], y, c[1]), (0, 1, 0), sh)
    def quad(self, p0, p1, p2, p3, n, sh):
        self.tri(p0, p1, p2, n, sh); self.tri(p0, p2, p3, n, sh)

HW = {"motorway": 9, "trunk": 9, "primary": 8, "secondary": 7, "tertiary": 6, "residential": 5,
      "unclassified": 4, "service": 3.5, "track": 3, "path": 1.4, "footway": 1.3, "steps": 1.3, "cycleway": 1.6}

def set_origin(db):
    global LAT0, LON0, M_LON
    la, lo = [], []
    for (blob,) in db.execute("select geom from multipolygons"):
        g = parse_gpkg(blob)
        if g is None: continue
        stack = [g]
        while stack:
            q = stack.pop()
            if isinstance(q, np.ndarray): la += [q[:, 1].min(), q[:, 1].max()]; lo += [q[:, 0].min(), q[:, 0].max()]
            elif isinstance(q, list): stack += q
    LAT0 = (min(la) + max(la)) / 2; LON0 = (min(lo) + max(lo)) / 2
    M_LON = 111320.0 * math.cos(math.radians(LAT0))

def main():
    gp = sys.argv[1]
    db = sqlite3.connect(gp)
    set_origin(db)
    mesh = Mesh()
    foot = []
    xs, zs = [], []
    areas, builds, roads = [], [], []
    for row in db.execute("select geom,building,landuse,natural,leisure,other_tags,osm_id,osm_way_id from multipolygons"):
        g = parse_gpkg(row[0])
        if g is None: continue
        polys = [g] if (len(g) and isinstance(g[0], np.ndarray)) else g
        for pg in polys:
            if not pg: continue
            ring = to_local(pg[0])
            if len(ring) > 1 and ring[0] == ring[-1]: ring = ring[:-1]
            if len(ring) < 3: continue
            for x, z in ring: xs.append(x); zs.append(z)
            if row[1]:
                builds.append((ring, row[1], row[5] or "", row[6] or row[7] or 0))
            else:
                tag = row[3] or row[2] or row[4]
                if tag: areas.append((ring, tag))
    wl = []
    for row in db.execute("select geom,highway,waterway from lines"):
        g = parse_gpkg(row[0])
        if g is None or not isinstance(g, np.ndarray): continue
        line = to_local(g)
        if row[1] in HW: roads.append((line, HW[row[1]]))
        elif row[2] in ("river", "stream", "canal"): wl.append((line, 3.0 if row[2] != "river" else 6.0))
        for x, z in line: xs.append(x); zs.append(z)
    x0, x1, z0, z1 = min(xs) - 400, max(xs) + 400, min(zs) - 400, max(zs) + 400
    # suelo
    mesh.quad((x0, 0, z0), (x1, 0, z0), (x1, 0, z1), (x0, 0, z1), (0, 1, 0), 0.90)
    shade = {"water": 0.70, "reservoir": 0.70, "basin": 0.70, "wetland": 0.78, "mud": 0.78, "wood": 0.80, "forest": 0.80,
             "scrub": 0.84, "grass": 0.95, "meadow": 0.95, "grassland": 0.95, "sand": 1.0, "beach": 1.0}
    for ring, tag in sorted(areas, key=lambda a: abs(area2(a[0])), reverse=True):
        ar = abs(area2(ring)) / 2
        mesh.flat(ring, 0.05 if ar > 200000 else (0.07 if ar > 20000 else 0.09), shade.get(tag, 0.94))
    for line, w in wl:
        for a, b in zip(line, line[1:]): ribbon(mesh, a, b, w, 0.12, 0.70)
    for line, w in sorted(roads, key=lambda r: r[1], reverse=True):
        for a, b in zip(line, line[1:]): ribbon(mesh, a, b, w, 0.16 + (0.01 if w < 3 else 0), 1.0)
    # edificios (referencia: bloques de 5 plantas de hormigón con balcones, cornisas y caja de escalera)
    FH = 2.9
    for ring, kind, tags, oid in builds:
        m = re.search(r'"building:levels"=>"(\d+)', tags)
        lv = int(m.group(1)) if m else (1 if kind == "house" else 2)
        h = lv * FH + 0.3
        s = area2(ring)
        edges = []
        for k in range(len(ring)):
            a, b = ring[k], ring[(k + 1) % len(ring)]
            dx, dz = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dz)
            if L < 1e-6: continue
            nx, nz = (dz / L, -dx / L) if s > 0 else (-dz / L, dx / L)
            edges.append((a, b, L, nx, nz))
            mesh.quad((a[0], 0.0, a[1]), (b[0], 0.0, b[1]), (b[0], h, b[1]), (a[0], h, a[1]), (nx, 0, nz), 1.0)
        mesh.flat(ring, h, 1.0)
        if lv >= 2:
            for a, b, L, nx, nz in edges:                       # cornisas entre plantas y borde del techo
                for f in range(1, lv + 1):
                    y = h if f == lv else f * FH
                    ledge(mesh, a, b, nx, nz, y, 0.18, 0.30 if f == lv else 0.18, 0.96)
        if lv >= 4 and len(edges) >= 3:
            ordered = sorted(edges, key=lambda e: -e[2])
            for a, b, L, nx, nz in ordered[:2]:                 # balcones en los dos lados largos
                if L < 8: continue
                ux, uz = (b[0] - a[0]) / L, (b[1] - a[1]) / L
                for f in range(1, lv):
                    y = f * FH
                    for t0 in (0.18, 0.58):                      # dos balcones por planta y lado
                        p0 = (a[0] + ux * L * t0, a[1] + uz * L * t0); p1 = (a[0] + ux * L * (t0 + 0.24), a[1] + uz * L * (t0 + 0.24))
                        balcony(mesh, p0, p1, nx, nz, y)
            a, b, L, nx, nz = min(edges, key=lambda e: e[2])      # caja de escalera sobre el techo
            cx = sum(p[0] for p in ring) / len(ring); cz = sum(p[1] for p in ring) / len(ring)
            mx, mz = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            tx, tz = cx + 0.45 * (mx - cx), cz + 0.45 * (mz - cz)
            ux, uz = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            box(mesh, tx, tz, ux, uz, 1.8, 1.8, h, h + 2.6)
        foot.append([round(c, 2) for p in ring for c in p])
    mesh.flush()
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "map.bin"), "wb") as f:
        f.write(b"LP3D"); f.write(struct.pack("<I", len(mesh.chunks)))
        for v, i in mesh.chunks:
            f.write(struct.pack("<II", len(v), len(i)))
            f.write(np.array(v, dtype="<f4").tobytes()); f.write(np.array(i, dtype="<u2").tobytes())
    sx = (START_LL[1] - LON0) * M_LON; sz = -(START_LL[0] - LAT0) * M_LAT
    st = (sx, sz)
    if any(pip(f, sx, sz) for f in foot):
        print("AVISO: el punto de inicio cae dentro de un edificio; se mueve al punto libre más cercano")
        free = [(sx + dx, sz + dz) for dx in range(-30, 31) for dz in range(-30, 31) if not any(pip(f, sx + dx, sz + dz) for f in foot)]
        st = min(free, key=lambda q: (q[0]-sx)**2 + (q[1]-sz)**2)
    with open(os.path.join(OUT, "meta.json"), "w") as f: json.dump({"startX": round(st[0], 1), "startZ": round(st[1], 1)}, f)
    with open(os.path.join(OUT, "footprints.json"), "w") as f: json.dump(foot, f, separators=(",", ":"))
    print("inicio x %.1f z %.1f" % st); print("trozos", len(mesh.chunks), "edificios", len(builds), "calles", len(roads), "áreas", len(areas),
          "límites x %.0f..%.0f z %.0f..%.0f" % (x0, x1, z0, z1))

def pip(flat, x, z):
    c = False; n = len(flat) // 2; j = n - 1
    for i in range(n):
        xi, zi, xj, zj = flat[2*i], flat[2*i+1], flat[2*j], flat[2*j+1]
        if (zi > z) != (zj > z) and x < (xj - xi) * (z - zi) / (zj - zi) + xi: c = not c
        j = i
    return c

def ledge(mesh, a, b, nx, nz, y, out, t, sh):
    A1 = (a[0] + nx * out, a[1] + nz * out); B1 = (b[0] + nx * out, b[1] + nz * out)
    mesh.quad((a[0], y, a[1]), (b[0], y, b[1]), (B1[0], y, B1[1]), (A1[0], y, A1[1]), (0, 1, 0), sh)
    mesh.quad((A1[0], y - t, A1[1]), (B1[0], y - t, B1[1]), (B1[0], y, B1[1]), (A1[0], y, A1[1]), (nx, 0, nz), sh)

def balcony(mesh, p0, p1, nx, nz, y):
    d = 1.3
    q0 = (p0[0] + nx * d, p0[1] + nz * d); q1 = (p1[0] + nx * d, p1[1] + nz * d)
    mesh.quad((p0[0], y, p0[1]), (p1[0], y, p1[1]), (q1[0], y, q1[1]), (q0[0], y, q0[1]), (0, 1, 0), 0.97)     # losa
    mesh.quad((q0[0], y - 0.2, q0[1]), (q1[0], y - 0.2, q1[1]), (q1[0], y, q1[1]), (q0[0], y, q0[1]), (nx, 0, nz), 0.92)
    mesh.quad((q0[0], y, q0[1]), (q1[0], y, q1[1]), (q1[0], y + 1.0, q1[1]), (q0[0], y + 1.0, q0[1]), (nx, 0, nz), 0.88)  # baranda

def box(mesh, cx, cz, ux, uz, hu, hv, y0, y1):
    vx, vz = -uz, ux
    c = [(cx + ux*hu + vx*hv, cz + uz*hu + vz*hv), (cx - ux*hu + vx*hv, cz - uz*hu + vz*hv),
         (cx - ux*hu - vx*hv, cz - uz*hu - vz*hv), (cx + ux*hu - vx*hv, cz + uz*hu - vz*hv)]
    nrm = [(vx, vz), (-ux, -uz), (-vx, -vz), (ux, uz)]
    for k in range(4):
        a, b = c[k], c[(k + 1) % 4]
        mesh.quad((a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], y1, b[1]), (a[0], y1, a[1]), (nrm[k][0], 0, nrm[k][1]), 1.0)
    mesh.quad((c[0][0], y1, c[0][1]), (c[1][0], y1, c[1][1]), (c[2][0], y1, c[2][1]), (c[3][0], y1, c[3][1]), (0, 1, 0), 1.0)

def ribbon(mesh, a, b, w, y, sh):
    dx, dz = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dz)
    if L < 1e-6: return
    px, pz = -dz / L * w / 2, dx / L * w / 2
    mesh.quad((a[0]+px, y, a[1]+pz), (b[0]+px, y, b[1]+pz), (b[0]-px, y, b[1]-pz), (a[0]-px, y, a[1]-pz), (0, 1, 0), sh)

main()
