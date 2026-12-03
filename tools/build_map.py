#!/usr/bin/env python3
"""
Convierte data/lp.gpkg (OpenStreetMap, Los Pinos) en la malla 3D que carga el juego:
  app/src/main/assets/map.bin         (mallas por trozos: x y z nx ny nz sombra)
  app/src/main/assets/footprints.json (contornos de edificios para colisiones)
Uso:  python3 tools/build_map.py data/holguin.gpkg   (necesita Python 3 y numpy)
El origen (0,0) es el centro del mapa; app/src/main/assets/meta.json guarda el punto de inicio del jugador.
Ejes: x = este, y = arriba, z = sur (el norte es -z). Origen = centro del mapa.
Altura del terreno: el mapa NO trae datos de altura -> el suelo es plano (y = 0).
Vértice = x y z nx ny nz sombra r g b (10 floats). Casi todo es blanco; el edificio especial lleva color.
"""
import json, math, os, re, sqlite3, struct, sys
import numpy as np

LAT0, LON0 = 20.89098, -75.81833
M_LAT = 110540.0
M_LON = 111320.0 * math.cos(math.radians(LAT0))
SPECIAL_LL = (20.87880, -76.24396)  # edificio con forma y color propios (foto del usuario)
HOUSE_LL = (20.87854, -76.24390)    # casa de 2 plantas con porche, balcones y tinacos (foto del usuario)
HOUSE2_LL = (20.87852, -76.24401)   # casa blanca/menta con rejas blancas, balaustrada y tanque azul (foto del usuario)
HOUSE3_LL = (20.87854, -76.24422)   # casa con balcón de balaustres, pared amarilla de ladrillo y portal enrejado (foto del usuario)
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
    def __init__(self): self.chunks = []; self.v = []; self.i = []; self.col = (1.0, 1.0, 1.0)
    def tri(self, a, b, c, n, sh):
        if len(self.v) + 3 > 65000: self.flush()
        base = len(self.v)
        for q in (a, b, c): self.v.append((q[0], q[1], q[2], n[0], n[1], n[2], sh) + self.col)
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
        flat_ring = [c for p in ring for c in p]
        special = pip(flat_ring, (SPECIAL_LL[1] - LON0) * M_LON, -(SPECIAL_LL[0] - LAT0) * M_LAT)
        house = pip(flat_ring, (HOUSE_LL[1] - LON0) * M_LON, -(HOUSE_LL[0] - LAT0) * M_LAT)
        house2 = pip(flat_ring, (HOUSE2_LL[1] - LON0) * M_LON, -(HOUSE2_LL[0] - LAT0) * M_LAT)
        house3 = pip(flat_ring, (HOUSE3_LL[1] - LON0) * M_LON, -(HOUSE3_LL[0] - LAT0) * M_LAT)
        mesh.col = CREAM if special else (HOUSE_WALL if house else ((0.95, 0.94, 0.90) if house2 else ((0.93, 0.90, 0.80) if house3 else (1.0, 1.0, 1.0))))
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
        if special:
            special_building(mesh, ring, h, FH)
        elif house:
            special_house(mesh, ring, h)
        elif house2:
            special_house2(mesh, ring, h)
        elif house3:
            special_house3(mesh, ring, h)
        elif lv >= 2:
            for a, b, L, nx, nz in edges:                       # cornisas entre plantas y borde del techo
                for f in range(1, lv + 1):
                    y = h if f == lv else f * FH
                    ledge(mesh, a, b, nx, nz, y, 0.18, 0.30 if f == lv else 0.18, 0.96)
        if lv >= 4 and len(edges) >= 3 and not special:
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
        foot.append([round(c, 2) for p in ring for c in p] + [round(h, 2)])      # el último número es la altura
        mesh.col = (1.0, 1.0, 1.0)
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

CREAM = (1.0, 0.94, 0.76); CREAM2 = (0.90, 0.84, 0.64); WHITE = (1.0, 1.0, 1.0)
GRAYC = (0.62, 0.60, 0.56); LGRAY = (0.80, 0.78, 0.74); DARK = (0.22, 0.16, 0.13); SLAT = (0.97, 0.97, 0.95)

class Fr:
    """Marco local de una pared: origen O, u a lo largo, n hacia afuera."""
    def __init__(s, O, u, n): s.O, s.u, s.n = O, u, n
    def p(s, a, d, y): return (s.O[0] + s.u[0] * a + s.n[0] * d, y, s.O[1] + s.u[1] * a + s.n[1] * d)

def vq(m, f, a0, a1, d, y0, y1, col):
    m.col = col
    m.quad(f.p(a0, d, y0), f.p(a1, d, y0), f.p(a1, d, y1), f.p(a0, d, y1), (f.n[0], 0, f.n[1]), 1.0)

def hq(m, f, a0, a1, d0, d1, y, col, up):
    m.col = col
    m.quad(f.p(a0, d0, y), f.p(a1, d0, y), f.p(a1, d1, y), f.p(a0, d1, y), (0, 1 if up else -1, 0), 1.0)

def sideq(m, f, a, d0, d1, y0, y1, sgn, col):
    m.col = col
    m.quad(f.p(a, d0, y0), f.p(a, d1, y0), f.p(a, d1, y1), f.p(a, d0, y1), (f.u[0] * sgn, 0, f.u[1] * sgn), 1.0)

def sq(m, f, a0, a1, d0, d1, y0, y1, col):
    hq(m, f, a0, a1, d0, d1, y1, col, True); hq(m, f, a0, a1, d0, d1, y0, col, False)
    vq(m, f, a0, a1, d1, y0, y1, col)
    sideq(m, f, a0, d0, d1, y0, y1, -1, col); sideq(m, f, a1, d0, d1, y0, y1, 1, col)

def louver(m, f, a0, a1, y0, y1, d=0.03):
    vq(m, f, a0, a1, d, y0, y1, SLAT)
    k = 0
    while y0 + 0.18 + k * 0.22 < y1 - 0.1:
        vq(m, f, a0, a1, d + 0.01, y0 + 0.18 + k * 0.22, y0 + 0.23 + k * 0.22, DARK); k += 1

def special_building(m, ring, h, FH):
    """Bloque de 5 plantas de la foto: cara sur con 4 balcones centrales, escalera a la derecha (este) que sube sobre el techo
    con alero, aleros en el techo, plinto gris, persianas blancas y alerones escalonados en la cara oeste. Color crema."""
    n = len(ring)
    cx = sum(p[0] for p in ring) / n; cz = sum(p[1] for p in ring) / n
    edges = [(ring[i], ring[(i + 1) % n]) for i in range(n) if math.hypot(ring[(i + 1) % n][0] - ring[i][0], ring[(i + 1) % n][1] - ring[i][1]) > 5]
    a, b = max(edges, key=lambda e: (e[0][1] + e[1][1]) / 2)           # arista sur (z mayor)
    S0, S1 = (a, b) if a[0] < b[0] else (b, a)
    L = math.hypot(S1[0] - S0[0], S1[1] - S0[1])
    u = ((S1[0] - S0[0]) / L, (S1[1] - S0[1]) / L)
    nn = (-u[1], u[0])
    if nn[0] * ((S0[0] + S1[0]) / 2 - cx) + nn[1] * ((S0[1] + S1[1]) / 2 - cz) < 0: nn = (u[1], -u[0])
    fs = Fr(S0, u, nn)
    t0, t1 = 0.26 * L, 0.72 * L                                          # tramo de balcones
    # plinto y cornisas
    sq(m, fs, 0, L, 0, 0.12, 0, 0.5, GRAYC)
    for f in range(1, 5): sq(m, fs, 0, L, 0, 0.1, f * FH - 0.15, f * FH, CREAM2)
    # aleros del techo
    sq(m, fs, 0, t0, 0, 1.1, h - 0.05, h + 0.15, LGRAY)
    sq(m, fs, t0, t1, 0, 1.7, h - 0.05, h + 0.15, LGRAY)
    # planta baja: porche con baranda y puerta
    sq(m, fs, t0, t1, 0, 1.0, 0, 0.35, GRAYC)
    vq(m, fs, t0, t1, 1.0, 0.35, 1.2, WHITE)
    vq(m, fs, (t0 + t1) / 2 - 0.5, (t0 + t1) / 2 + 0.5, 0.03, 0.35, 2.2, DARK)
    # balcones de las plantas 2 a 5
    for f in range(1, 5):
        y = f * FH
        sq(m, fs, t0 + 0.2, t1 - 0.2, 0, 1.4, y - 0.2, y, CREAM2)
        vq(m, fs, t0 + 0.2, t1 - 0.2, 1.4, y, y + 1.0, WHITE)
        sideq(m, fs, t0 + 0.2, 0, 1.4, y, y + 1.0, -1, WHITE); sideq(m, fs, t1 - 0.2, 0, 1.4, y, y + 1.0, 1, WHITE)
        c = (t0 + t1) / 2
        vq(m, fs, c - 0.9, c - 0.1, 0.03, y, y + 2.1, DARK)
        louver(m, fs, c + 0.15, c + 0.95, y + 0.3, y + 2.0)
    # caja de escalera (este): sube sobre el techo, con alero y persianas
    mid = (t1 + 0.5 + L) / 2
    m.col = CREAM
    box(m, S0[0] + u[0] * mid - nn[0] * 5.0, S0[1] + u[1] * mid - nn[1] * 5.0, u[0], u[1], (L - t1 - 0.5) / 2, 5.0, h, h + 1.6)
    sq(m, fs, t1 + 0.3, L + 0.5, -10.0, 0.8, h + 1.6, h + 1.8, LGRAY)
    cw = (t1 + L) / 2
    for f in range(0, 5):
        louver(m, fs, cw - 0.55, cw + 0.55, f * FH + 0.8, f * FH + 2.0)
    louver(m, fs, cw - 0.55, cw + 0.55, h + 0.2, h + 1.3)
    # tramo oeste de la cara sur: persianas
    for f in range(0, 5):
        louver(m, fs, 0.5, 1.7, f * FH + 0.8, f * FH + 2.0)
    # cara oeste: alerones escalonados y persianas
    W1 = max((e for e in [(S0, ring[(ring.index(S0) - 1) % n]), (S0, ring[(ring.index(S0) + 1) % n])]), key=lambda e: abs(e[1][1] - e[0][1]))[1]
    Lw = math.hypot(W1[0] - S0[0], W1[1] - S0[1])
    uw = ((W1[0] - S0[0]) / Lw, (W1[1] - S0[1]) / Lw)
    nw = (-uw[1], uw[0])
    if nw[0] * (S0[0] - cx) + nw[1] * (S0[1] - cz) < 0 and nw[0] > 0: nw = (uw[1], -uw[0])
    if nw[0] > 0: nw = (-nw[0], -nw[1])                                   # hacia el oeste
    fw = Fr(S0, uw, nw)
    for f in range(1, 5):
        y = f * FH
        a0 = 1.0 if f % 2 else 4.0
        sq(m, fw, a0, a0 + 2.0, 0, 0.9, y - 0.18, y, CREAM2)
        vq(m, fw, a0, a0 + 2.0, 0.9, y, y + 0.9, WHITE)
    for f in range(0, 5):
        louver(m, fw, 7.5, 8.7, f * FH + 0.8, f * FH + 2.0)
        louver(m, fw, 10.5, 11.7, f * FH + 0.8, f * FH + 2.0)

HOUSE_WALL = (0.93, 0.85, 0.70); ORANGE = (0.95, 0.70, 0.48); GRAYD = (0.42, 0.42, 0.40); CONC = (0.74, 0.72, 0.67)
ROOFC = (0.20, 0.22, 0.26); RAIL = (0.24, 0.17, 0.14); TANK = (0.74, 0.74, 0.70); DOORC = (0.22, 0.25, 0.28)

def cyl(m, cx, cz, r, y0, y1, col, n=12):
    m.col = col
    pts = [(cx + r * math.cos(2 * math.pi * k / n), cz + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    for k in range(n):
        a, b = pts[k], pts[(k + 1) % n]
        mx, mz = (a[0] + b[0]) / 2 - cx, (a[1] + b[1]) / 2 - cz
        L = math.hypot(mx, mz)
        m.quad((a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], y1, b[1]), (a[0], y1, a[1]), (mx / L, 0, mz / L), 1.0)
        m.tri((cx, y1, cz), (a[0], y1, a[1]), (b[0], y1, b[1]), (0, 1, 0), 1.0)

def special_house(m, ring, h):
    """Casa de 2 plantas de la foto. FRENTE = cara norte (corta): ventana con persianas, balcón grande con porche y puerta,
    columna, balcón estrecho. COSTADO = cara oeste (larga): zócalo gris, entrada a la escalera, ventanita y muro calado;
    techo oscuro con tres tinacos cerca de la esquina noroeste."""
    FH = 3.0
    n = len(ring)
    cx = sum(p[0] for p in ring) / n; cz = sum(p[1] for p in ring) / n
    m.col = ROOFC; m.flat(ring, h + 0.05, 1.0)
    p0 = min(ring, key=lambda q: q[0] + q[1])                      # esquina noroeste
    others = [q for q in ring if q is not p0]
    nst = max((q for q in others if abs(q[1] - p0[1]) < 2.0), key=lambda q: math.hypot(q[0] - p0[0], q[1] - p0[1]))   # extremo este de la cara norte
    wst = max((q for q in others if abs(q[0] - p0[0]) < 6.0 and q[1] - p0[1] > 5.0), key=lambda q: q[1])               # extremo sur de la cara oeste
    Ln = math.hypot(nst[0] - p0[0], nst[1] - p0[1]); un = ((nst[0] - p0[0]) / Ln, (nst[1] - p0[1]) / Ln)
    nn = (-un[1], un[0])
    if nn[0] * (p0[0] - cx) + nn[1] * (p0[1] - cz) < 0: nn = (un[1], -un[0])
    fn = Fr(p0, un, nn)
    Lw = math.hypot(wst[0] - p0[0], wst[1] - p0[1]); uw = ((wst[0] - p0[0]) / Lw, (wst[1] - p0[1]) / Lw)
    nw = (-uw[1], uw[0])
    if nw[0] * (p0[0] - cx) + nw[1] * (p0[1] - cz) < 0: nw = (uw[1], -uw[0])
    fw = Fr(p0, uw, nw)
    D = 0.05
    # ---------- FRENTE (norte) ----------  a crece hacia el este; el costado (oeste) queda en a = 0
    vq(m, fn, 0, Ln, D, 0.6, 3.0, ORANGE)
    vq(m, fn, 0, Ln, D, 0.0, 0.6, GRAYD)
    vq(m, fn, 4.4, Ln, D, 2.6, 3.4, GRAYD)                        # franja manchada bajo la ventana de la izquierda
    sq(m, fn, 4.3, Ln + 0.2, 0, 0.5, h - 0.05, h + 0.12, LGRAY)    # alero del tramo de la ventana
    louver(m, fn, 4.8, 5.4, 0.9, 2.4, 0.09); louver(m, fn, 4.8, 5.4, 3.9, 5.4, 0.09)
    sq(m, fn, 0, 4.4, 0, 1.1, 0, 0.12, GRAYC)                      # piso del porche
    sq(m, fn, 1.9, 4.4, 0, 1.1, FH - 0.2, FH, CONC)               # losa del balcón grande / techo del porche
    sq(m, fn, 0.1, 1.6, 0, 0.8, FH - 0.2, FH, CONC)               # losa del balcón estrecho
    vq(m, fn, 1.9, 4.4, 1.1, FH, FH + 1.0, RAIL); sideq(m, fn, 1.9, 0, 1.1, FH, FH + 1.0, -1, RAIL); sideq(m, fn, 4.4, 0, 1.1, FH, FH + 1.0, 1, RAIL)
    vq(m, fn, 0.1, 1.6, 0.8, FH, FH + 1.0, RAIL); sideq(m, fn, 0.1, 0, 0.8, FH, FH + 1.0, -1, RAIL); sideq(m, fn, 1.6, 0, 0.8, FH, FH + 1.0, 1, RAIL)
    vq(m, fn, 2.6, 3.4, 0.08, FH, FH + 2.3, DOORC)                # puerta del balcón grande
    louver(m, fn, 3.6, 4.2, FH + 0.4, FH + 2.0, 0.09)
    vq(m, fn, 0.6, 1.2, 0.08, FH, FH + 2.1, DOORC); louver(m, fn, 0.3, 0.55, FH + 0.4, FH + 2.0, 0.09)  # balcón estrecho
    vq(m, fn, 2.5, 3.3, 0.08, 0.12, 2.4, DOORC)                   # puerta de la planta baja
    louver(m, fn, 3.5, 4.2, 0.9, 2.4, 0.09)
    sq(m, fn, 1.65, 1.95, 0.7, 1.0, 0, FH - 0.2, CONC)            # columna del porche
    louver(m, fn, 0.5, 1.3, 0.9, 2.4, 0.09)
    # ---------- COSTADO (oeste) ----------
    vq(m, fw, 0, Lw, D, 0.0, 3.0, GRAYD)                          # planta baja gris
    vq(m, fw, 0.15, 1.0, 0.08, 0.1, 2.5, DOORC)                   # entrada a la escalera
    vq(m, fw, 1.2, 2.0, 0.08, 4.0, 5.0, RAIL)                     # ventanita alta
    for r in range(4):                                             # celosía
        for c in range(2):
            vq(m, fw, 2.3 + c * 0.45, 2.3 + c * 0.45 + 0.28, 0.08, 3.6 + r * 0.42, 3.6 + r * 0.42 + 0.28, RAIL)
    # ---------- tinacos en el techo (cerca de la esquina noroeste) ----------
    for a, d in ((1.2, -1.4), (2.5, -1.5), (1.9, -3.3)):
        px, _, pz = fw.p(a, d, 0)
        m.col = GRAYD
        box(m, px, pz, 1.0, 0.0, 0.55, 0.55, h, h + 0.55)
        cyl(m, px, pz, 0.7, h + 0.55, h + 1.7, TANK)

MINT = (0.80, 0.90, 0.86); OCHRE = (0.82, 0.66, 0.32); CONC2 = (0.70, 0.68, 0.63); BLUEG = (0.33, 0.52, 0.58)
ROOF2 = (0.60, 0.58, 0.54); BLUE = (0.12, 0.34, 0.86); WHITEW = (0.95, 0.94, 0.90); BLOCK = (0.55, 0.54, 0.51)

def house_frames(ring):
    """Esquina noroeste p0, marco del frente (cara norte, a hacia el este) y del costado (cara oeste, a hacia el sur)."""
    n = len(ring)
    cx = sum(p[0] for p in ring) / n; cz = sum(p[1] for p in ring) / n
    p0 = min(ring, key=lambda q: q[0] + q[1])
    others = [q for q in ring if q is not p0]
    nst = max((q for q in others if abs(q[1] - p0[1]) < 2.0), key=lambda q: math.hypot(q[0] - p0[0], q[1] - p0[1]))
    wst = max((q for q in others if abs(q[0] - p0[0]) < 6.0 and q[1] - p0[1] > 5.0), key=lambda q: q[1])
    Ln = math.hypot(nst[0] - p0[0], nst[1] - p0[1]); un = ((nst[0] - p0[0]) / Ln, (nst[1] - p0[1]) / Ln)
    nn = (-un[1], un[0])
    if nn[0] * (p0[0] - cx) + nn[1] * (p0[1] - cz) < 0: nn = (un[1], -un[0])
    Lw = math.hypot(wst[0] - p0[0], wst[1] - p0[1]); uw = ((wst[0] - p0[0]) / Lw, (wst[1] - p0[1]) / Lw)
    nw = (-uw[1], uw[0])
    if nw[0] * (p0[0] - cx) + nw[1] * (p0[1] - cz) < 0: nw = (uw[1], -uw[0])
    return Fr(p0, un, nn), Ln, Fr(p0, uw, nw), Lw

def grille(m, f, a0, a1, y0, y1, d, back, bar=WHITE):
    vq(m, f, a0, a1, d, y0, y1, back)
    a = a0 + 0.1
    while a < a1 - 0.05:
        vq(m, f, a, a + 0.035, d + 0.03, y0, y1, bar); a += 0.22
    y = y0 + 0.2
    while y < y1 - 0.05:
        vq(m, f, a0, a1, d + 0.04, y, y + 0.035, bar); y += 0.32
    vq(m, f, a0, a1, d + 0.05, y0, y0 + 0.04, bar); vq(m, f, a0, a1, d + 0.05, y1 - 0.04, y1, bar)

def celosia(m, f, a0, a1, y0, y1, d=0.07):
    vq(m, f, a0, a1, d, y0, y1, (0.92, 0.92, 0.88))
    cs = 0.22; nx = max(1, int((a1 - a0) / cs)); ny = max(1, int((y1 - y0) / cs))
    for i in range(nx):
        for j in range(ny):
            if (i + j) % 2 == 0:
                vq(m, f, a0 + i * (a1 - a0) / nx + 0.04, a0 + (i + 1) * (a1 - a0) / nx - 0.04,
                   d + 0.01, y0 + j * (y1 - y0) / ny + 0.04, y0 + (j + 1) * (y1 - y0) / ny - 0.04, (0.55, 0.55, 0.52))

def special_house2(m, ring, h):
    """Casa de 2 plantas (foto 2). FRENTE = cara norte: planta baja menta con base ocre, dos rejas blancas con columna
    central, losa de concreto con balaustrada, planta alta blanca con dos balcones enrejados y ventana de persianas.
    COSTADO = cara oeste: celosías blancas. Techo de concreto con tanque azul en la esquina noroeste."""
    FH = 3.0
    m.col = ROOF2; m.flat(ring, h + 0.05, 1.0)
    fn, Ln, fw, Lw = house_frames(ring)
    D = 0.05
    # ---- FRENTE (norte): a crece hacia el este ----
    vq(m, fn, 0, Ln, D, 0.0, 3.0, MINT)
    vq(m, fn, 0, Ln, D + 0.01, 0.0, 1.0, OCHRE)
    sq(m, fn, 0, Ln, 0, 1.1, 0, 0.12, GRAYC)                           # piso del portal
    sq(m, fn, 0, Ln, 0, 1.1, FH - 0.25, FH, CONC2)                     # losa entre plantas (techo del portal)
    sq(m, fn, 0, Ln, 0, 0.7, h - 0.05, h + 0.22, CONC2)                # losa del techo con vuelo
    grille(m, fn, 0.35, 2.35, 0.2, 2.7, 0.6, DOORC); grille(m, fn, 2.75, 4.75, 0.2, 2.7, 0.6, DOORC)   # rejas planta baja
    sq(m, fn, 2.35, 2.75, 0.5, 0.9, 0, FH - 0.25, MINT)                # columna central
    sq(m, fn, 2.35, 2.75, 0.5, 0.9, 0, 1.0, OCHRE)
    louver(m, fn, 5.3, 6.3, 0.9, 2.4, 0.09)                            # ventana de persianas (izquierda)
    # planta alta: rejas de balcón sobre balaustrada
    for a0, a1 in ((0.25, 2.3), (2.8, 4.85)):
        vq(m, fn, a0, a1, 1.1, FH, FH + 0.9, WHITE)                    # balaustrada
        vq(m, fn, a0, a1, 1.1, FH + 0.9, FH + 1.0, CONC2)
        grille(m, fn, a0, a1, FH + 0.95, h - 0.1, 0.08, BLUEG)
    vq(m, fn, 2.3, 2.8, 1.1, FH, FH + 1.0, OCHRE)                      # pilastra mostaza entre balaustradas
    sideq(m, fn, 0.25, 0, 1.1, FH, FH + 1.0, -1, WHITE)
    louver(m, fn, 5.3, 6.3, FH + 0.9, FH + 2.4, 0.09)                  # ventana de persianas alta
    # ---- COSTADO (oeste) ----
    vq(m, fw, 0, Lw, D, 0.0, 3.0, MINT)
    vq(m, fw, 0, Lw, D + 0.01, 0.0, 1.0, OCHRE)
    celosia(m, fw, 0.6, 1.0, FH + 0.5, FH + 2.5)                       # celosía angosta (planta alta)
    celosia(m, fw, 1.5, 2.6, 0.5, FH + 2.6)                            # celosía alta de dos plantas
    # ---- techo: tanque azul sobre pedestal de bloques (noroeste) y bloques grises (centro) ----
    px, _, pz = fw.p(1.3, -1.6, 0)
    m.col = BLOCK; box(m, px, pz, 1.0, 0.0, 1.1, 0.55, h, h + 0.7)
    cyl(m, px, pz, 0.95, h + 0.7, h + 2.3, BLUE, 14)
    for a in (4.0, 4.9):
        qx, _, qz = fn.p(a, -2.6, 0)
        cyl(m, qx, qz, 0.45, h, h + 1.3, BLOCK, 8)

YELLOW = (0.95, 0.82, 0.42); BRICKY = (0.80, 0.66, 0.34); STAIN = (0.47, 0.45, 0.41); BLUEBRICK = (0.60, 0.64, 0.72)
CREAMG = (0.88, 0.84, 0.74); IRON = (0.10, 0.10, 0.12); IVORY = (0.95, 0.90, 0.78); GBASE = (0.62, 0.63, 0.66)

def special_house3(m, ring, h):
    """Casa de 2 plantas (foto 3). FRENTE = cara norte, vista de frente desde el norte (el este queda a la izquierda de la foto,
    el oeste a la derecha). De oeste a este (a crece hacia el este): ala crema con ventana de persianas y ventana de hierro
    forjado; pilar de ladrillo gris-azul; portal con reja negra y toldo; pilar; balcón con balaustres y pared amarilla de
    ladrillo con reja y aire acondicionado; pilastra amarilla. Franja gris manchada entre plantas. Techo de concreto."""
    FH = 2.9
    m.col = ROOF2; m.flat(ring, h + 0.05, 1.0)
    fn, Ln, fw, Lw = house_frames(ring)
    k = Ln / 6.7                                                        # escala por si el ancho cambia
    A = lambda v: v * k
    D = 0.05
    # planta baja
    vq(m, fn, 0, Ln, D, 0.7, 2.5, CREAMG)
    vq(m, fn, 0, A(3.2), D + 0.01, 0.0, 0.7, GBASE)                       # base de ladrillo gris (ala oeste)
    vq(m, fn, 0, A(3.2), D, 2.5, 3.6, STAIN)                              # franja manchada
    vq(m, fn, A(5.8), Ln, D, 2.5, 3.6, STAIN)
    # ala oeste (derecha de la foto)
    louver(m, fn, A(1.22), A(2.52), 3.8, 5.1, 0.09)                      # ventana alta de persianas grises
    grille(m, fn, A(0.96), A(2.35), 0.6, 1.9, 0.09, (0.25, 0.28, 0.30), IRON)   # ventana de hierro forjado
    # pilares de ladrillo gris-azul
    sq(m, fn, A(3.0), A(3.25), 0, 0.15, 0, 2.5, BLUEBRICK)
    sq(m, fn, A(5.75), A(6.4), 0, 0.15, 0, 2.5, BLUEBRICK)
    # portal: reja negra, persiana interior, puerta y toldo
    vq(m, fn, A(3.25), A(5.75), 0.25, 0.1, 2.4, DOORC)
    louver(m, fn, A(4.96), A(5.7), 1.0, 2.1, 0.27)
    grille(m, fn, A(3.25), A(5.75), 0.1, 2.4, 0.12, DOORC, IRON)
    sq(m, fn, A(3.2), A(5.8), 0, 0.8, 2.5, 2.62, (0.55, 0.55, 0.57))      # toldo
    # losa del balcón
    sq(m, fn, A(3.1), A(5.9), 0, 0.55, FH - 0.3, FH, STAIN)
    # balcón: balaustres de marfil sobre fondo oscuro
    vq(m, fn, A(3.2), A(5.8), 0.55, FH, FH + 0.85, (0.20, 0.18, 0.17))
    bx = A(3.3)
    while bx < A(5.7):
        vq(m, fn, bx, bx + 0.17, 0.57, FH + 0.08, FH + 0.78, IVORY); bx += 0.34
    vq(m, fn, A(3.2), A(5.8), 0.57, FH + 0.78, FH + 0.9, IVORY); vq(m, fn, A(3.2), A(5.8), 0.57, FH, FH + 0.08, IVORY)
    sideq(m, fn, A(3.2), 0, 0.57, FH, FH + 0.9, -1, IVORY); sideq(m, fn, A(5.8), 0, 0.57, FH, FH + 0.9, 1, IVORY)
    # pared amarilla de ladrillo detrás del balcón
    vq(m, fn, A(3.2), A(5.8), 0.06, FH, h - 0.1, YELLOW)
    y = FH + 0.2
    while y < h - 0.2:
        vq(m, fn, A(3.2), A(5.8), 0.07, y, y + 0.03, BRICKY); y += 0.22
    grille(m, fn, A(3.92), A(4.75), FH + 1.0, FH + 1.95, 0.09, (0.25, 0.28, 0.30), IRON)   # ventana con hierro forjado
    louver(m, fn, A(5.26), A(5.85), FH + 1.0, FH + 1.95, 0.09)
    sq(m, fn, A(3.65), A(4.2), 0.0, 0.32, FH + 2.0, FH + 2.5, (0.92, 0.92, 0.94))    # aire acondicionado
    vq(m, fn, A(5.8), Ln, 0.06, FH, h - 0.1, YELLOW)                       # pilastra amarilla
    # alero del techo
    sq(m, fn, 0, Ln, 0, 0.5, h - 0.05, h + 0.2, (0.62, 0.58, 0.52))
    # costado oeste: liso (sin foto); franja gris entre plantas para ligarlo con el frente
    vq(m, fw, 0, Lw, D, 2.5, 3.6, STAIN)
    # bloque en el techo (esquina noreste, como en la foto)
    qx, _, qz = fn.p(A(6.35), -0.6, 0)
    m.col = BLOCK; box(m, qx, qz, 1.0, 0.0, 0.3, 0.3, h, h + 0.55)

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
