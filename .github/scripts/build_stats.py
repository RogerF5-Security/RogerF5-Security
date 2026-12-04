"""Genera las tarjetas animadas de estadísticas del perfil (assets/telemetry.svg y assets/signal.svg).

Sin dependencias externas ni servicios de terceros: consulta la API GraphQL de GitHub
con el token del workflow y dibuja SVG propios con la paleta de la marca.

Uso:
    GITHUB_TOKEN=... python .github/scripts/build_stats.py            # consulta la API
    python .github/scripts/build_stats.py --from-json datos.json      # datos guardados (pruebas)
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import os
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

USER = "RogerF5-Security"
ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets"

# Paleta de la marca (igual que hero.svg / footer.svg)
BG, FG, LIME, TEAL, AMBER = "#080d12", "#eff5ec", "#c6f66b", "#6bded8", "#ffb347"
MONO = "Consolas, 'Liberation Mono', Menlo, monospace"
SANS = "Arial, Helvetica, sans-serif"

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionCount } }
      }
    }
    pullRequests(states: MERGED, first: 100) {
      totalCount
      nodes { repository { owner { login } } }
    }
  }
}
"""


def fetch(token: str) -> dict:
    """Consulta GraphQL; lanza excepción ante errores para que el workflow falle visible."""
    body = json.dumps({"query": QUERY, "variables": {"login": USER}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {token}", "User-Agent": "rf5-profile-stats"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    if data.get("errors"):
        raise RuntimeError(f"GraphQL: {data['errors']}")
    return data


def summarize(data: dict) -> dict:
    """Reduce la respuesta de la API a las métricas que se dibujan."""
    u = data["data"]["user"]
    repos = u["repositories"]
    langs: collections.Counter = collections.Counter()
    colors: dict[str, str] = {}
    for node in repos["nodes"]:
        for edge in node["languages"]["edges"]:
            name = edge["node"]["name"]
            langs[name] += edge["size"]
            colors[name] = edge["node"]["color"] or TEAL
    total = sum(langs.values()) or 1
    top = [(n, s / total * 100, colors[n]) for n, s in langs.most_common(6)]
    cal = u["contributionsCollection"]["contributionCalendar"]
    weeks = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in cal["weeks"]]
    external = sum(
        1 for p in u["pullRequests"]["nodes"] if p["repository"]["owner"]["login"] != USER
    )
    return {
        "repos": repos["totalCount"],
        "stars": sum(n["stargazerCount"] for n in repos["nodes"]),
        "followers": u["followers"]["totalCount"],
        "contributions": cal["totalContributions"],
        "merged": u["pullRequests"]["totalCount"],
        "external": external,
        "langs": top,
        "weeks": weeks,
        "date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


STYLE = """
  <style>
    .line { opacity: 0; animation: type .5s steps(12, end) forwards; }
    .bar { transform-box: fill-box; transform-origin: left center; transform: scaleX(0);
           animation: grow 1.1s cubic-bezier(.2,.8,.2,1) forwards; }
    .cursor { animation: blink 1s steps(1, end) infinite; }
    .trace { stroke-dasharray: var(--len); stroke-dashoffset: var(--len);
             animation: draw 3.2s ease-out .3s forwards; }
    .sweep { animation: sweep 6s linear 3.5s infinite; opacity: 0; }
    .crt { animation: flicker 8s steps(1, end) infinite; }
    @keyframes flicker { 0%, 100% { opacity: .05; } 37% { opacity: .1; } 38% { opacity: .05; } 74% { opacity: .09; } 75% { opacity: .05; } }
    .pulse { transform-box: fill-box; transform-origin: center; animation: pulse 2s ease-in-out infinite; }
    @keyframes type { to { opacity: 1; } }
    @keyframes grow { to { transform: scaleX(1); } }
    @keyframes blink { 50% { opacity: 0; } }
    @keyframes draw { to { stroke-dashoffset: 0; } }
    @keyframes sweep { 0% { transform: translateX(0); opacity: .9; } 100% { transform: translateX(var(--w)); opacity: .9; } }
    @keyframes pulse { 0%, 100% { transform: scale(1); opacity: 1; } 50% { transform: scale(1.8); opacity: .35; } }
    @media (prefers-reduced-motion: reduce) {
      .line, .bar, .trace { animation: none; opacity: 1; transform: none; stroke-dashoffset: 0; }
      .cursor, .sweep, .pulse, .crt { animation: none; }
    }
  </style>"""


def frame(w: int, h: int, title: str, desc: str, body: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none" role="img" aria-labelledby="title description">
  <title id="title">{escape(title)}</title>
  <desc id="description">{escape(desc)}</desc>{STYLE}
  <rect width="{w}" height="{h}" rx="20" fill="{BG}"/>
  <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="19" stroke="{LIME}" stroke-opacity=".22"/>
{body}
  <defs><pattern id="crt" width="4" height="4" patternUnits="userSpaceOnUse"><path d="M0 .5H4" stroke="{FG}"/></pattern></defs>
  <rect class="crt" width="{w}" height="{h}" rx="20" fill="url(#crt)" opacity=".05"/>
</svg>
"""


def telemetry_svg(s: dict) -> str:
    w, h = 1000, 470
    rows = [
        ("repos públicos", s["repos"]),
        ("contribuciones / 12 meses", s["contributions"]),
        ("PRs integrados", s["merged"]),
        ("PRs en proyectos externos", s["external"]),
        ("estrellas", s["stars"]),
    ]
    out = [
        # Barra de ventana de terminal
        f'  <path d="M0 64H{w}" stroke="{FG}" stroke-opacity=".1"/>',
        f'  <circle cx="40" cy="32" r="7" fill="{AMBER}"/><circle cx="64" cy="32" r="7" fill="{FG}" fill-opacity=".25"/><circle cx="88" cy="32" r="7" fill="{LIME}"/>',
        f'  <text x="120" y="39" font-family="{MONO}" font-size="20" fill="{FG}" fill-opacity=".7">rf5@lab:~$ <tspan fill="{LIME}">./telemetry --public --verbose</tspan></text>',
        f'  <g font-family="{MONO}" font-size="25">',
    ]
    y = 124
    for i, (label, value) in enumerate(rows):
        delay = 0.35 + i * 0.45
        dots = "." * max(2, 26 - len(label))
        out.append(
            f'    <text class="line" style="animation-delay:{delay:.2f}s" x="40" y="{y}" fill="{FG}">'
            f'<tspan fill="{LIME}">[+]</tspan> {escape(label)} <tspan fill="{FG}" fill-opacity=".28">{dots}</tspan> '
            f'<tspan fill="{TEAL}" font-weight="700">{value}</tspan></text>'
        )
        y += 50
    end = 0.35 + len(rows) * 0.45
    out.append(
        f'    <text class="line" style="animation-delay:{end:.2f}s" x="40" y="{y + 6}" fill="{AMBER}">[*] '
        f'<tspan fill="{FG}" fill-opacity=".8">status: hunting</tspan> <tspan class="cursor" fill="{LIME}">█</tspan></text>'
    )
    out.append("  </g>")

    # Columna de lenguajes
    x0, bw = 640, 310
    out.append(f'  <path d="M600 92V420" stroke="{FG}" stroke-opacity=".1"/>')
    out.append(
        f'  <text x="{x0}" y="112" font-family="{MONO}" font-size="18" letter-spacing="2" fill="{FG}" fill-opacity=".6">// LENGUAJES</text>'
    )
    ly = 150
    for i, (name, pct, color) in enumerate(s["langs"]):
        delay = 0.6 + i * 0.2
        out += [
            f'  <text x="{x0}" y="{ly}" font-family="{SANS}" font-size="20" fill="{FG}">{escape(name)}'
            f'<tspan x="{x0 + bw}" text-anchor="end" font-family="{MONO}" fill="{FG}" fill-opacity=".7">{pct:.1f}%</tspan></text>',
            f'  <rect x="{x0}" y="{ly + 10}" width="{bw}" height="8" rx="4" fill="{FG}" fill-opacity=".07"/>',
            f'  <rect class="bar" style="animation-delay:{delay:.2f}s" x="{x0}" y="{ly + 10}" '
            f'width="{max(bw * pct / 100, 6):.1f}" height="8" rx="4" fill="{color}"/>',
        ]
        ly += 47
    out.append(
        f'  <text x="40" y="{h - 26}" font-family="{MONO}" font-size="15" fill="{FG}" fill-opacity=".4">'
        f'actualizado {s["date"]} · fuente: API de GitHub (datos públicos)</text>'
    )
    return frame(
        w, h, "Roger F5 — telemetría pública de GitHub",
        f"{s['repos']} repositorios públicos, {s['contributions']} contribuciones en 12 meses, "
        f"{s['merged']} PRs integrados ({s['external']} en proyectos externos), {s['stars']} estrellas. "
        "Lenguajes: " + ", ".join(f"{n} {p:.1f}%" for n, p, _ in s["langs"]) + ".",
        "\n".join(out),
    )


def signal_svg(s: dict) -> str:
    w, h = 1000, 280
    weeks = s["weeks"][-52:] or [0]
    peak = max(weeks) or 1
    left, right, top, base = 40, 960, 96, 228
    step = (right - left) / max(len(weeks) - 1, 1)
    pts = [(left + i * step, base - (v / peak) * (base - top)) for i, v in enumerate(weeks)]
    path = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    length = sum(((pts[i][0] - pts[i - 1][0]) ** 2 + (pts[i][1] - pts[i - 1][1]) ** 2) ** 0.5 for i in range(1, len(pts)))
    pi = weeks.index(max(weeks))
    px, py = pts[pi]
    area = path + f" L{right} {base} L{left} {base} Z"
    body = f"""  <defs>
    <linearGradient id="fill" x1="0" y1="{top}" x2="0" y2="{base}" gradientUnits="userSpaceOnUse">
      <stop stop-color="{LIME}" stop-opacity=".22"/><stop offset="1" stop-color="{LIME}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="beam" x1="0" y1="0" x2="1" y2="0">
      <stop stop-color="{TEAL}" stop-opacity="0"/><stop offset="1" stop-color="{TEAL}" stop-opacity=".55"/>
    </linearGradient>
    <clipPath id="plot"><rect x="{left}" y="{top - 20}" width="{right - left}" height="{base - top + 20}"/></clipPath>
  </defs>
  <text x="40" y="52" font-family="{MONO}" font-size="18" letter-spacing="2" fill="{FG}" fill-opacity=".6">SIGNAL // ACTIVIDAD · 52 SEMANAS</text>
  <text x="960" y="52" text-anchor="end" font-family="{MONO}" font-size="18" fill="{LIME}">{s['contributions']} contribuciones</text>
  <g stroke="{FG}" stroke-opacity=".06">{''.join(f'<path d="M{left} {y}H{right}"/>' for y in range(top, base + 1, 33))}</g>
  <path d="{area}" fill="url(#fill)"/>
  <path class="trace" style="--len:{length:.0f}" d="{path}" stroke="{LIME}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>
  <g clip-path="url(#plot)"><rect class="sweep" style="--w:{right - left}px" x="{left - 60}" y="{top - 20}" width="60" height="{base - top + 20}" fill="url(#beam)"/></g>
  <circle class="pulse" cx="{px:.1f}" cy="{py:.1f}" r="5" fill="{AMBER}"/>
  <text x="{min(px + 12, right - 4):.1f}" y="{max(py - 10, top - 4):.1f}" text-anchor="{'end' if px > right - 160 else 'start'}" font-family="{MONO}" font-size="15" fill="{AMBER}">pico: {max(weeks)}/sem</text>
  <path d="M{left} {base}H{right}" stroke="{FG}" stroke-opacity=".2"/>
  <text x="{left}" y="{base + 32}" font-family="{MONO}" font-size="14" fill="{FG}" fill-opacity=".4">hace 12 meses</text>
  <text x="{right}" y="{base + 32}" text-anchor="end" font-family="{MONO}" font-size="14" fill="{FG}" fill-opacity=".4">hoy</text>"""
    return frame(
        w, h, "Roger F5 — actividad de las últimas 52 semanas",
        f"{s['contributions']} contribuciones en 12 meses; pico de {max(weeks)} en una semana.",
        body,
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--from-json", help="respuesta GraphQL guardada, para pruebas sin token")
    args = ap.parse_args()
    if args.from_json:
        data = json.loads(Path(args.from_json).read_text(encoding="utf-8"))
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("Falta GITHUB_TOKEN (o usa --from-json).")
        data = fetch(token)
    stats = summarize(data)
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "telemetry.svg").write_text(telemetry_svg(stats), encoding="utf-8", newline="\n")
    (ASSETS / "signal.svg").write_text(signal_svg(stats), encoding="utf-8", newline="\n")
    print(f"STATS_OK repos={stats['repos']} contrib={stats['contributions']} merged={stats['merged']}")


if __name__ == "__main__":
    main()
