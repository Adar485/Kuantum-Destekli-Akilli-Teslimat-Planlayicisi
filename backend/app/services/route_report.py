"""PDF route report in a journal-article style: each route drawn as a graph (stop = node, road = edge
labelled with its length) followed by a stop table with addresses.

`collect` reads one finished optimization run; `render_pdf` is pure (plain dicts in, PDF bytes out) so it can
be tested without a database.
"""

import io
import math
from datetime import date as Date
import matplotlib
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D
from matplotlib.figure import Figure
from matplotlib.patches import FancyArrowPatch
from sqlalchemy import select
from app.database.models import Depot, Order, PlanVersion
from app.domain.errors import DomainError
from app.optimization.routing import haversine
from app.optimization.validation import LOCAL

PAGE = (8.27, 11.69)  # A4 portrait, inches
LEFT, RIGHT = 0.11, 0.89  # text block (figure fractions)
TOP, BOTTOM = 0.91, 0.075
BLACK, GREY = "#000000", "#4d4d4d"
STYLE = {
    "pdf.fonttype": 42,  # embedded TrueType: selectable, searchable text (ç ğ ı ş included)
    "font.family": "serif",
    "font.serif": ["STIXGeneral", "DejaVu Serif"],
    "mathtext.fontset": "stix",
}
SOLVERS = {
    "PYVRP": "PyVRP",
    "QAOA": "QAOA",
    "EXACT": "Tam sayım",
    "SIMULATED_ANNEALING": "Benzetimli tavlama",
    "RANDOM_SAMPLING": "Rastgele örnekleme",
}
MONTHS = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()


def _address(item):
    parts = [item.address_text, getattr(item, "district", ""), getattr(item, "city", "")]
    return ", ".join(p.strip() for p in parts if p and p.strip())


def _clock(value):
    return value.astimezone(LOCAL).strftime("%H:%M") if value else "–"


def collect(db, run, label):
    """Describe one finished run as plain data. Road lengths come from the matrix the solver itself used."""
    if not run.result_plan_version_id or not run.snapshot:
        raise DomainError(422, "RUN_HAS_NO_PLAN", f"{label} çalıştırmasının kayıtlı bir rota planı yok.")
    plan = db.get(PlanVersion, run.result_plan_version_id)
    snapshot = run.snapshot
    matrix = (snapshot.get("matrix") or {}).get("distances_m")
    factor = float(snapshot.get("settings", {}).get("road_factor", 1.3))
    index = {order["id"]: i + 1 for i, order in enumerate(snapshot["orders"])}
    addresses = {
        o.id: _address(o)
        for o in db.scalars(select(Order).where(Order.org_id == run.org_id, Order.id.in_(list(index)))).all()
    }
    depot = db.scalar(select(Depot).where(Depot.org_id == run.org_id))
    depot_address = _address(depot) if depot else "Depo"

    def length(a, b, pa, pb):
        if matrix and a is not None and b is not None:
            return matrix[a][b]
        return round(haversine({"lat": pa[0], "lng": pa[1]}, {"lat": pb[0], "lng": pb[1]}) * factor)

    routes = []
    for route in plan.routes:
        nodes = []
        for stop in sorted(route.stops, key=lambda s: s.sequence):
            is_depot = stop.stop_type != "DELIVERY"
            count = sum(1 for n in nodes if n["kind"] == "stop")
            nodes.append(
                {
                    "kind": "depot" if is_depot else "stop",
                    "label": "D" if is_depot else str(count + 1),
                    "address": depot_address if is_depot else addresses.get(stop.order_id, "–"),
                    "time": _clock(stop.departure_at if stop.stop_type == "DEPOT_START" else stop.arrival_at),
                    "lat": float(stop.lat),
                    "lng": float(stop.lng),
                    "matrix_index": 0 if is_depot else index.get(stop.order_id),
                }
            )
        edges = [
            length(a["matrix_index"], b["matrix_index"], (a["lat"], a["lng"]), (b["lat"], b["lng"]))
            for a, b in zip(nodes, nodes[1:])
        ]
        routes.append(
            {
                "wave": route.wave_no,
                "nodes": nodes,
                "edges": edges,
                "distance_m": sum(edges),
                "duration_s": route.duration_s,
            }
        )
    metrics = run.metrics or {}
    return {
        "label": label,
        "solver": run.solver_mode.value,
        "qubits": metrics.get("logical_qubits"),
        "shots": metrics.get("total_shots"),
        "routes": routes,
    }


# ---------------------------------------------------------------- formatting helpers


def _km(meters):
    return f"{meters / 1000:.1f}".replace(".", ",")


def _minutes(seconds):
    h, m = divmod(round(seconds / 60), 60)
    return f"{h} sa {m} dk" if h else f"{m} dk"


def _long_date(day):
    try:
        d = Date.fromisoformat(str(day))
    except ValueError:
        return str(day)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def _fit(text, limit):
    return text if len(text) <= limit else text[: limit - 1].rstrip(" ,") + "…"


def _solver(section):
    return SOLVERS.get(section["solver"], section["solver"])


# ---------------------------------------------------------------- page furniture


class Document:
    """Running header, page numbers and figure/table counters."""

    def __init__(self, pdf, day):
        self.pdf, self.day = pdf, day
        self.page_no = self.figure_no = self.table_no = 0

    def page(self):
        self.page_no += 1
        fig = Figure(figsize=PAGE)
        if self.page_no > 1:
            fig.text(LEFT, 0.955, "Teslimat Rotası Planlama Raporu", fontsize=8.5, style="italic", color=GREY)
            fig.text(RIGHT, 0.955, _long_date(self.day), fontsize=8.5, style="italic", color=GREY, ha="right")
            _hline(fig, 0.948, 0.4)
        fig.text(0.5, 0.04, str(self.page_no), fontsize=9, ha="center")
        return fig

    def save(self, fig):
        self.pdf.savefig(fig)


def _hline(fig, y, width, x0=LEFT, x1=RIGHT):
    fig.add_artist(Line2D([x0, x1], [y, y], lw=width, color=BLACK, transform=fig.transFigure))


def _heading(fig, y, text, size=11.5):
    fig.text(LEFT, y, text, fontsize=size, fontweight="bold", va="baseline")


def _caption(fig, y, label, text, size=9.5, leading=0.0155):
    """Journal caption: bold label followed by regular text, wrapped by measured width to the text block.
    Returns the y of the next line."""
    renderer = FigureCanvasAgg(fig).get_renderer()

    def width(artist):
        return artist.get_window_extent(renderer).width / (fig.dpi * PAGE[0])

    mark = fig.text(LEFT, y, label, fontsize=size, fontweight="bold", va="baseline")
    x = LEFT + width(mark) + 0.006
    words = text.split()
    while words:
        line = fig.text(x, y, words[0], fontsize=size, va="baseline")
        used = 1
        while used < len(words):
            line.set_text(" ".join(words[: used + 1]))
            if x + width(line) > RIGHT:
                line.set_text(" ".join(words[:used]))
                break
            used += 1
        words = words[used:]
        if words:
            x, y = LEFT, y - leading
    return y - leading


def _table(fig, y, columns, header, rows, row_h=0.0185, size=9):
    """Three-rule (booktabs) table. columns: [(x, align)] in figure fractions. Returns the y below it."""
    _hline(fig, y, 1.0)
    y -= row_h * 0.72
    for (x, align), text in zip(columns, header):
        fig.text(x, y, text, fontsize=size, fontweight="bold", ha=align, va="baseline")
    y -= row_h * 0.42
    _hline(fig, y, 0.5)
    y -= row_h * 0.78
    for row in rows:
        for (x, align), text in zip(columns, row):
            fig.text(x, y, text, fontsize=size, ha=align, va="baseline")
        y -= row_h
    y += row_h * 0.55
    _hline(fig, y, 1.0)
    return y - 0.012


# ---------------------------------------------------------------- graph drawing


def _positions(nodes):
    """Place nodes by real coordinates (kept to scale), so the graph resembles the map."""
    lat0 = sum(n["lat"] for n in nodes) / len(nodes)
    xs = [n["lng"] * math.cos(math.radians(lat0)) for n in nodes]
    ys = [n["lat"] for n in nodes]
    span = max(max(xs) - min(xs), max(ys) - min(ys)) or 1e-6
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    return [((x - cx) / span, (y - cy) / span) for x, y in zip(xs, ys)]


def _separate(points, gap=0.07, rounds=60):
    """Nudge near-coincident nodes apart so circles and labels stay readable."""
    pts = [list(p) for p in points]
    for _ in range(rounds):
        moved = False
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                dx, dy = pts[j][0] - pts[i][0], pts[j][1] - pts[i][1]
                d = math.hypot(dx, dy)
                if d >= gap:
                    continue
                if d < 1e-9:
                    dx, dy, d = math.cos(i + j), math.sin(i + j), 1
                push = (gap - d) / 2
                pts[i][0] -= dx / d * push
                pts[i][1] -= dy / d * push
                pts[j][0] += dx / d * push
                pts[j][1] += dy / d * push
                moved = True
        if not moved:
            break
    return pts


def _graph(ax, route):
    ax.set_axis_off()
    nodes = route["nodes"]
    # The depot appears twice (start and return); the graph keeps one node per place.
    unique, mapping = [], []
    for n in nodes:
        key = "depot" if n["kind"] == "depot" else n["label"]
        if key not in unique:
            unique.append(key)
        mapping.append(unique.index(key))
    first = {u: mapping.index(u) for u in range(len(unique))}
    pts = _separate(_positions([nodes[first[u]] for u in range(len(unique))]))
    pos = [pts[m] for m in mapping]
    pad = 0.1
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    ax.set_xlim(min(xs) - pad, max(xs) + pad)
    ax.set_ylim(min(ys) - pad, max(ys) + pad)
    ax.set_aspect("equal", adjustable="box")
    seen = {}
    for k, meters in enumerate(route["edges"]):
        a, b = pos[k], pos[k + 1]
        pair = tuple(sorted((mapping[k], mapping[k + 1])))
        seen[pair] = seen.get(pair, 0) + 1
        bend = 0.0 if seen[pair] == 1 else 0.28  # a return along the same road is drawn as a curve
        ax.add_patch(
            FancyArrowPatch(
                a, b, arrowstyle="-|>", mutation_scale=8, lw=0.75, color=BLACK,
                connectionstyle=f"arc3,rad={bend}", shrinkA=8, shrinkB=8, zorder=1,
            )
        )
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        if bend:
            mx, my = mx - (b[1] - a[1]) * bend / 2, my + (b[0] - a[0]) * bend / 2
        ax.text(
            mx, my, _km(meters), fontsize=7.5, style="italic", ha="center", va="center", zorder=3,
            bbox={"boxstyle": "square,pad=0.12", "fc": "white", "ec": "none"},
        )
    for u, key in enumerate(unique):
        x, y = pts[u]
        depot = key == "depot"
        ax.scatter(
            [x], [y], s=150 if depot else 170, marker="s" if depot else "o",
            c=BLACK if depot else "white", edgecolors=BLACK, linewidths=0.8, zorder=4,
        )
        ax.text(
            x, y, "D" if depot else key, fontsize=7.5, ha="center", va="center",
            color="white" if depot else BLACK, zorder=5,
        )


# ---------------------------------------------------------------- pages


def _title_page(doc, sections):
    fig = doc.page()
    fig.text(0.5, 0.885, "Teslimat Rotası Planlama Raporu", fontsize=18, ha="center", va="baseline")
    fig.text(
        0.5, 0.857, "Klasik ve kuantum optimizasyon çözümlerinin karşılaştırması",
        fontsize=11.5, style="italic", ha="center", va="baseline",
    )
    fig.text(0.5, 0.832, f"Plan tarihi: {_long_date(doc.day)}", fontsize=10, ha="center", va="baseline")
    _hline(fig, 0.815, 0.6)

    _heading(fig, 0.78, "1. Karşılaştırmalı sonuçlar")
    doc.table_no += 1
    y = _caption(fig, 0.752, f"Tablo {doc.table_no}.", "Klasik ve kuantum çözümlerin özet ölçütleri.")
    classical, quantum = sections
    rows = [
        ["Rota sayısı", *[str(len(s["routes"])) for s in sections]],
        ["Teslimat noktası sayısı", *[str(sum(len(r["nodes"]) - 2 for r in s["routes"])) for s in sections]],
        ["Toplam mesafe (km)", *[_km(sum(r["distance_m"] for r in s["routes"])) for s in sections]],
        ["Toplam süre", *[_minutes(sum(r["duration_s"] for r in s["routes"])) for s in sections]],
        ["Mantıksal kübit sayısı", *[str(s["qubits"]) if s["qubits"] else "–" for s in sections]],
        ["Toplam ölçüm (shot)", *[f"{s['shots']:,}".replace(",", ".") if s["shots"] else "–" for s in sections]],
    ]
    columns = [(LEFT + 0.005, "left"), (0.63, "center"), (0.82, "center")]
    header = ["Ölçüt", f"Klasik ({_solver(classical)})", f"Kuantum ({_solver(quantum)})"]
    _table(fig, y + 0.004, columns, header, rows, row_h=0.0215, size=10)
    doc.save(fig)


def _stop_rows(route):
    rows = []
    for k, node in enumerate(route["nodes"]):
        is_last = k == len(route["nodes"]) - 1
        label = "D" if node["kind"] == "depot" else node["label"]
        place = ("Depo (dönüş) – " if is_last else "Depo – " if node["kind"] == "depot" else "") + node["address"]
        distance = "–" if k == 0 else _km(route["edges"][k - 1])
        rows.append([label, _fit(place, 74), distance, node["time"]])
    return rows


def _route_pages(doc, number, section, index, route, heading):
    fig = doc.page()
    y = TOP
    if heading:
        _heading(fig, y, f"{number}. {section['label']} ({_solver(section)})")
        y -= 0.03
    title = f"{number}.{index} Rota {index}" + (f" ({route['wave']}. tur)" if route["wave"] > 1 else "")
    _heading(fig, y, title, size=10.5)
    y -= 0.012

    ax = fig.add_axes((LEFT, y - 0.40, RIGHT - LEFT, 0.39))
    _graph(ax, route)
    y -= 0.425
    doc.figure_no += 1
    stops = len(route["nodes"]) - 2
    y = _caption(
        fig, y, f"Şekil {doc.figure_no}.",
        f"{section['label']}, rota {index}: {stops} teslimat noktası, {_km(route['distance_m'])} km, "
        f"{_minutes(route['duration_s'])}. Kenar etiketleri karayolu mesafesidir (km).",
    )
    y -= 0.012

    doc.table_no += 1
    table = doc.table_no
    y = _caption(fig, y, f"Tablo {table}.", f"Rota {index} durak sırası, adresler ve planlanan saatler.")
    columns = [(LEFT + 0.012, "center"), (LEFT + 0.04, "left"), (0.80, "right"), (RIGHT - 0.005, "right")]
    header = ["No", "Adres", "Mesafe (km)", "Saat"]
    rows = _stop_rows(route)
    row_h = 0.0185
    while rows:
        fit = max(1, int((y - BOTTOM - 0.03) / row_h))
        chunk, rows = rows[:fit], rows[fit:]
        _table(fig, y, columns, header, chunk, row_h=row_h)
        doc.save(fig)
        if rows:
            fig = doc.page()
            y = _caption(fig, TOP, f"Tablo {table}", "(devam).")


def render_pdf(day, sections):
    out = io.BytesIO()
    with matplotlib.rc_context(STYLE), PdfPages(out) as pdf:
        doc = Document(pdf, day)
        _title_page(doc, sections)
        for number, section in enumerate(sections, 2):
            for index, route in enumerate(section["routes"], 1):
                _route_pages(doc, number, section, index, route, heading=index == 1)
        info = pdf.infodict()
        info["Title"] = f"Teslimat Rotası Planlama Raporu – {_long_date(day)}"
        info["Creator"] = "QUANTUM Smart Delivery Planner"
    return out.getvalue()
