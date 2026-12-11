"""Generate side-by-side animated ASCII art + terminal whoami hero SVGs.

    python scripts/build_ascii.py

Inspired by ascii.rest (@bas3line): pure CSS-animated frame-by-frame monospace
ASCII SVG (no JS, prefers-reduced-motion fallback, dark/light themes matched
pixel-for-pixel to GitHub's native <pre> surface so it blends seamlessly inside
a unified global terminal README).

Layout:
  - Left : 60x24 analytic raytraced 3D ringed planet (2x2 supersampled, real
           ring shadow on globe + planet eclipse on ring, Cassini & Encke gaps,
           rotating atmosphere, orbiting amber satellite, starfield & meteor)
  - Right: neofetch-style terminal readout synced with InfiniteScope's profile

Outputs:
    assets/scope-dark.svg   (matches GitHub dark <pre> #161b22)
    assets/scope-light.svg  (matches GitHub light <pre> #f6f8fa)
"""
from __future__ import annotations

import html
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

# Left ASCII viewport dimensions
COLS = 60
ROWS = 24
FRAMES = 40
FPS = 10
DURATION = FRAMES / FPS  # 4.0s seamless loop

FONT_SIZE = 10.8
LINE_H = 13.0
PAD_X = 6
PAD_Y = 16

# Combined side-by-side canvas (left ASCII ~395px, right terminal ~455px)
WIDTH = 860
HEIGHT = int(round(PAD_Y + (ROWS - 1) * LINE_H + 14))

PLANET_RAMP = " .,:;i!~+=*#%@$"

Vec3 = tuple[float, float, float]


def add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm(a: Vec3) -> Vec3:
    L = math.sqrt(dot(a, a)) or 1.0
    return (a[0] / L, a[1] / L, a[2] / L)


def rot_x(v: Vec3, a: float) -> Vec3:
    c, s = math.cos(a), math.sin(a)
    return (v[0], v[1] * c - v[2] * s, v[1] * s + v[2] * c)


def rot_y(v: Vec3, a: float) -> Vec3:
    c, s = math.cos(a), math.sin(a)
    return (v[0] * c + v[2] * s, v[1], -v[0] * s + v[2] * c)


def rot_z(v: Vec3, a: float) -> Vec3:
    c, s = math.cos(a), math.sin(a)
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c, v[2])


# Planet orientation
TILT_X = 0.28    # front of ring sweeps gracefully across lower equator
TILT_Z = 0.25    # diagonal sweep from lower-left to upper-right


def world_to_local(v: Vec3) -> Vec3:
    return rot_x(rot_z(v, -TILT_Z), -TILT_X)


def local_to_world(v: Vec3) -> Vec3:
    return rot_z(rot_x(v, TILT_X), TILT_Z)


CAM_POS: Vec3 = (0.0, 0.0, 5.8)
LIGHT_DIR: Vec3 = norm((-0.66, 0.44, 0.61))

PLANET_R = 1.0
RING_IN = 1.34
RING_OUT = 2.36
SAT_R = 2.55


def ring_density(r: float) -> float:
    if r < RING_IN or r > RING_OUT:
        return 0.0
    if 1.86 < r < 1.97:
        return 0.0  # Cassini division
    if 2.24 < r < 2.28:
        return 0.0  # Encke gap
    if r < 1.54:
        return 0.36 + 0.14 * math.sin((r - RING_IN) * 28.0)
    if r <= 1.86:
        return 0.86 + 0.14 * math.sin(r * 24.0)
    return 0.68 + 0.14 * math.cos(r * 22.0)


def intersect_sphere(ro: Vec3, rd: Vec3, r: float) -> float | None:
    b = dot(ro, rd)
    c = dot(ro, ro) - r * r
    disc = b * b - c
    if disc < 0.0:
        return None
    t = -b - math.sqrt(disc)
    return t if t > 0.0 else None


def intersect_ring(ro_l: Vec3, rd_l: Vec3) -> tuple[float, float, float] | None:
    if abs(rd_l[1]) < 1e-6:
        return None
    t = -ro_l[1] / rd_l[1]
    if t <= 0.0:
        return None
    px = ro_l[0] + rd_l[0] * t
    pz = ro_l[2] + rd_l[2] * t
    r = math.hypot(px, pz)
    if RING_IN <= r <= RING_OUT and ring_density(r) > 0.0:
        return (t, r, math.atan2(pz, px))
    return None


def sample_ray(u: float, v: float, phase: float, sat_pos: Vec3) -> tuple[float, str]:
    rd = norm((u, v, -3.20))
    ro = CAM_POS

    ro_l = world_to_local(ro)
    rd_l = world_to_local(rd)
    ld_l = world_to_local(LIGHT_DIR)

    t_sph = intersect_sphere(ro, rd, PLANET_R)
    hit_ring = intersect_ring(ro_l, rd_l)
    t_ring = hit_ring[0] if hit_ring else None

    sat_ro = sub(ro, sat_pos)
    t_sat = intersect_sphere(sat_ro, rd, 0.082)

    best_t = 1e9
    kind = "bg"
    if t_sph is not None and t_sph < best_t:
        best_t, kind = t_sph, "planet"
    if t_ring is not None and t_ring < best_t:
        best_t, kind = t_ring, "ring"
    if t_sat is not None and t_sat < best_t:
        best_t, kind = t_sat, "sat"

    if kind == "sat":
        return (1.0, "m")

    if kind == "planet":
        hit = add(ro, mul(rd, best_t))
        n = norm(hit)
        hl = world_to_local(hit)
        hl_spin = rot_y(hl, -phase)
        lat = math.asin(max(-1.0, min(1.0, hl_spin[1] / PLANET_R)))
        lon = math.atan2(hl_spin[2], hl_spin[0])

        swirl = 0.22 * math.sin(lon * 2.0 + lat * 4.5) + 0.12 * math.cos(lon * 3.0 - lat * 6.0)
        bands = 0.14 * math.sin(lat * 11.0 + swirl) + 0.07 * math.cos(lat * 21.0 - swirl * 1.4)
        d_lat = lat + 0.32
        d_lon = math.atan2(math.sin(lon - 1.1), math.cos(lon - 1.1))
        storm = 0.16 * math.exp(-(d_lat * d_lat / 0.018 + d_lon * d_lon / 0.065))

        ndotl = dot(n, LIGHT_DIR)
        shadow = 1.0
        if ndotl > 0.0:
            sh = intersect_ring(hl, ld_l)
            if sh is not None:
                shadow = 1.0 - 0.74 * ring_density(sh[1])

        view_dir = mul(rd, -1.0)
        fresnel = (1.0 - max(0.0, dot(n, view_dir))) ** 2.6
        rim = 0.28 * fresnel * max(0.0, ndotl + 0.25)

        if ndotl <= -0.08:
            return (0.08 + 0.12 * fresnel, "s")

        diff = max(0.0, ndotl) * shadow
        lum = 0.09 + 0.82 * diff + (bands + storm) * (0.35 + 0.65 * diff) + rim
        lum = max(0.06, min(1.0, lum))
        tone = "h" if lum > 0.76 else ("p" if lum > 0.22 else "s")
        return (lum, tone)

    if kind == "ring":
        assert hit_ring is not None
        _, rr, ang = hit_ring
        dens = ring_density(rr)
        hit_w = add(ro, mul(rd, best_t))
        in_eclipse = intersect_sphere(hit_w, LIGHT_DIR, PLANET_R * 0.995) is not None
        shimmer = 0.5 + 0.5 * math.cos(ang * 3.0 - phase)
        base = dens * (0.62 + 0.30 * shimmer)
        if in_eclipse:
            return (max(0.08, base * 0.18), "s")
        front_boost = 1.08 if hit_w[2] > 0.0 else 0.88
        lum = min(0.95, base * front_boost)
        tone = "r2" if lum > 0.68 else "r"
        return (lum, tone)

    return (0.0, "bg")


def _make_stars() -> list[tuple[int, int, float, str]]:
    rng = random.Random(20250911)
    stars = []
    for _ in range(44):
        c = rng.randint(1, COLS - 2)
        r = rng.randint(1, ROWS - 2)
        if (r == 0 and (c < 18 or c > COLS - 14)) or (r == ROWS - 1 and (c < 16 or c > COLS - 14)):
            continue
        stars.append((c, r, rng.uniform(0, math.tau), rng.choice([".", ".", "·", "+", "*"])))
    return stars


STARS = _make_stars()


def render_frame(frame_idx: int) -> list[list[tuple[str, str]]]:
    phase = (frame_idx / FRAMES) * math.tau
    grid: list[list[tuple[str, str]]] = [[(" ", "s") for _ in range(COLS)] for _ in range(ROWS)]

    sat_ang = phase + 0.45
    sat_local = (SAT_R * math.cos(sat_ang), 0.14 * math.sin(sat_ang * 2.0), SAT_R * math.sin(sat_ang))
    sat_pos = local_to_world(sat_local)

    for c, r, st_phase, ch0 in STARS:
        tw = math.sin(phase + st_phase)
        if tw > 0.72:
            ch = "+" if ch0 in (".", "·") else "*"
        elif tw > -0.45:
            ch = ch0
        else:
            ch = " "
        if ch != " ":
            grid[r][c] = (ch, "s")

    # Subtle shooting star in upper-left sky (frames 8..15)
    if 8 <= frame_idx <= 15:
        k = frame_idx - 8
        mc = 5 + k * 2
        mr = 2 + k // 2
        for step, ch in enumerate(["*", ".", "`"]):
            sc, sr = mc - step * 2, mr - (step // 2)
            if 1 <= sc < COLS - 1 and 1 <= sr < ROWS - 1:
                grid[sr][sc] = (ch, "h" if step == 0 else "s")

    # Raytrace planet, rings & satellite (2x2 supersampled)
    # Tight horizontal framing so the full sweeping ring fills ~54 of 60 cols!
    aspect = 1.98
    view_h = 1.18

    for r in range(ROWS):
        for c in range(COLS):
            lum_sum = 0.0
            hits = 0
            tones: dict[str, int] = {}
            for sy in (-0.25, 0.25):
                for sx in (-0.25, 0.25):
                    ny = -((r + 0.5 + sy) / ROWS - 0.5) * 2.0
                    nx = ((c + 0.5 + sx) / COLS - 0.5) * 2.0
                    v = ny * view_h + 0.06
                    u = nx * view_h * (COLS / (ROWS * aspect))
                    lum, tone = sample_ray(u, v, phase, sat_pos)
                    if tone != "bg":
                        lum_sum += lum
                        hits += 1
                        tones[tone] = tones.get(tone, 0) + 1

            if hits == 0:
                continue

            if "m" in tones:
                grid[r][c] = ("@" if tones["m"] >= 2 else "*", "m")
                continue

            avg_lum = lum_sum / 4.0
            dom_tone = max(tones.items(), key=lambda kv: kv[1])[0]

            if dom_tone in ("r", "r2"):
                ring_chars = " .:-~=+#"
                idx = max(1, min(len(ring_chars) - 1, int(avg_lum * (len(ring_chars) - 1) + 0.5)))
                grid[r][c] = (ring_chars[idx], dom_tone)
            else:
                idx = max(1, min(len(PLANET_RAMP) - 1, int(avg_lum * (len(PLANET_RAMP) - 1) + 0.4)))
                grid[r][c] = (PLANET_RAMP[idx], dom_tone)

    # Subtle corner ticks framing the ASCII observatory viewport
    def put_str(row: int, col: int, text: str, tone: str) -> None:
        for i, ch in enumerate(text):
            if 0 <= col + i < COLS:
                grid[row][col + i] = (ch, tone)

    blink = "●" if (frame_idx // 5) % 2 == 0 else "○"
    put_str(0, 0, f"┌─ SCOPE {blink}", "u")
    tr = "FAR SIDE ─┐"
    put_str(0, COLS - len(tr), tr, "u")
    put_str(ROWS - 1, 0, "└─ 60×24 RAY", "u")
    br = "∞ ─┘"
    put_str(ROWS - 1, COLS - len(br), br, "u")

    return grid


def _row_tspans(row: list[tuple[str, str]], y: float) -> str:
    end = len(row)
    while end > 0 and row[end - 1][0] == " ":
        end -= 1
    if end == 0:
        return ""

    parts: list[str] = []
    i = 0
    while i < end:
        tone = row[i][1]
        j = i
        buf: list[str] = []
        while j < end and (row[j][1] == tone or row[j][0] == " "):
            buf.append(row[j][0])
            j += 1
        seg = html.escape("".join(buf))
        if tone == "p":
            parts.append(seg)
        else:
            parts.append(f'<tspan class="{tone}">{seg}</tspan>')
        i = j
    return f'<tspan x="{PAD_X}" y="{y:.1f}">{"".join(parts)}</tspan>'


THEMES = {
    "dark": dict(
        bg="#161b22",      # exact GitHub Dark <pre> background
        fg="#c9d1d9",
        bright="#f0f6fc",
        muted="#8b949e",
        dim="#545d68",
        hud="#6e7681",
        accent="#79c0ff",
        ring="#79c0ff",
        ring_hi="#a5d6ff",
        amber="#fbbf24",
        green="#3fb950",
        purple="#c084fc",
        rose="#fb7185",
        rule="#30363d",
    ),
    "light": dict(
        bg="#f6f8fa",      # exact GitHub Light <pre> background
        fg="#24292f",
        bright="#0550ae",
        muted="#57606a",
        dim="#8c959f",
        hud="#6e7781",
        accent="#0969da",
        ring="#0969da",
        ring_hi="#218bff",
        amber="#d97706",
        green="#1a7f37",
        purple="#8250df",
        rose="#cf222e",
        rule="#d0d7de",
    ),
}


def build_svg(theme_name: str, frames: list[list[list[tuple[str, str]]]]) -> str:
    c = THEMES[theme_name]
    step_pct = 100.0 / FRAMES

    frame_nodes = []
    for idx, grid in enumerate(frames):
        delay = idx / FPS
        lines = [_row_tspans(grid[r], PAD_Y + r * LINE_H) for r in range(ROWS)]
        inner = "".join(ln for ln in lines if ln)
        frame_nodes.append(
            f'<text class="fr" xml:space="preserve" style="animation-delay:{delay:.4f}s">{inner}</text>'
        )

    # Right column: personal info synced with user's edited README
    rx = 418
    ry0 = 32
    rlh = 22

    # (key, value, is_accent) — empty key = continuation line aligned cleanly after │
    rows_info = [
        ("motto", "去编织意义，去留下痕迹。", False),
        ("base", "成都 (30.57°N) ⇄ 舟山 (29.99°N)", False),
        ("focus", "AI Agent 工程 · 全栈 Web · 个人基础设施", False),
        ("", "· 和其他突然来兴趣的东西", False),
        ("interests", "Programming · Music · Photography", False),
        ("", "· Go to places I've never been", False),
        ("blog", "infinitescope.site", True),
        ("email", "Kzxia001@gmail.com", True),
    ]

    info_lines = []
    for i, (k, v, is_acc) in enumerate(rows_info):
        y = ry0 + 52 + i * rlh
        val_fill = c["accent"] if is_acc else c["fg"]
        sep = "│ " if k else "  "
        info_lines.append(
            f'<text x="{rx}" y="{y}" class="tm"><tspan class="tk">{k:<9}</tspan>'
            f'<tspan class="td"> {sep}</tspan><tspan fill="{val_fill}">{html.escape(v)}</tspan></text>'
        )

    swatches = [c["accent"], c["ring_hi"], c["purple"], c["rose"], c["amber"], c["green"]]
    sw_y = ry0 + 52 + len(rows_info) * rlh + 12
    sw_svg = "".join(
        f'<rect x="{rx + i * 22}" y="{sw_y}" width="14" height="10" rx="2" fill="{col}"/>'
        for i, col in enumerate(swatches)
    )
    prompt_x = rx + len(swatches) * 22 + 16

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}" role="img" aria-label="InfiniteScope — animated 3D ASCII ringed planet and terminal whoami">
  <title>InfiniteScope · 去编织意义，去留下痕迹。</title>
  <style>
    .fr {{
      font: {FONT_SIZE}px ui-monospace, 'JetBrains Mono', SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace;
      fill: {c['fg']};
      white-space: pre;
      visibility: hidden;
      animation: flip {DURATION:.2f}s steps(1, end) infinite;
    }}
    .fr .s {{ fill: {c['dim']}; }}
    .fr .u {{ fill: {c['hud']}; }}
    .fr .h {{ fill: {c['bright']}; }}
    .fr .r {{ fill: {c['ring']}; }}
    .fr .r2 {{ fill: {c['ring_hi']}; }}
    .fr .m {{ fill: {c['amber']}; font-weight: 700; }}
    @keyframes flip {{
      0% {{ visibility: visible; }}
      {step_pct:.4f}%, 100% {{ visibility: hidden; }}
    }}
    @media (prefers-reduced-motion: reduce) {{
      .fr {{ animation: none; }}
      .fr:first-of-type {{ visibility: visible; }}
      .cur {{ animation: none; }}
    }}
    .tm {{
      font: 12.8px ui-monospace, 'JetBrains Mono', SFMono-Regular, Menlo, Consolas, 'PingFang SC', 'Microsoft YaHei', monospace;
      fill: {c['fg']};
      white-space: pre;
    }}
    .th {{
      font: 700 15.5px ui-monospace, 'JetBrains Mono', SFMono-Regular, Menlo, Consolas, monospace;
      fill: {c['accent']};
    }}
    .tk {{ fill: {c['accent']}; font-weight: 600; }}
    .td {{ fill: {c['dim']}; }}
    .tm-muted {{ fill: {c['muted']}; }}
    .cur {{ animation: blink 1.1s steps(2, start) infinite; }}
    @keyframes blink {{ to {{ visibility: hidden; }} }}
  </style>
  <rect width="{WIDTH}" height="{HEIGHT}" fill="{c['bg']}"/>

  <!-- Left: raytraced animated 3D ASCII ringed planet -->
  <g>
    {"".join(frame_nodes)}
  </g>

  <!-- Right: neofetch-style terminal profile -->
  <g>
    <text x="{rx}" y="{ry0}" class="tm"><tspan class="tm-muted">$ </tspan><tspan fill="{c['green']}">scope</tspan><tspan class="tm-muted"> --whoami</tspan></text>
    <text x="{rx}" y="{ry0 + 25}" class="th">InfiniteScope<tspan fill="{c['muted']}" font-weight="400">@</tspan><tspan fill="{c['bright']}">far-side</tspan></text>
    <line x1="{rx}" y1="{ry0 + 35}" x2="{WIDTH - 12}" y2="{ry0 + 35}" stroke="{c['rule']}" stroke-width="1" stroke-dasharray="3 3"/>
    {"".join(info_lines)}
    {sw_svg}
    <text x="{prompt_x}" y="{sw_y + 9}" class="tm"><tspan class="tm-muted">~ </tspan><tspan fill="{c['green']}">❯</tspan><tspan fill="{c['accent']}" class="cur"> ▌</tspan></text>
  </g>
</svg>
'''


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    frames = [render_frame(i) for i in range(FRAMES)]
    for name in ("dark", "light"):
        out = ASSETS / f"scope-{name}.svg"
        svg = build_svg(name, frames)
        out.write_text(svg, encoding="utf-8")
        print(f"wrote {out.relative_to(ROOT)} ({len(svg):,} bytes)")


if __name__ == "__main__":
    main()
