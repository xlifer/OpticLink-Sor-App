"""Αντιστοίχιση SOR: τα .sor μιας καμπίνας με το Connectivity Report (.xlsx) της.

Το Connectivity Report έχει μία γραμμή ανά θύρα του patch panel της καμπίνας:

    <καμπίνα>_PP | [back:N] | -> | [front:k] | TrX-bY | [back:k] | -> | [BL] [OR] | #ίνα | <καμπίνα><->SDP…

Η μέτρηση με αριθμό N (…_1310_000N.sor) είναι η θύρα back:N. Από τη γραμμή της παίρνει
καλώδιο, αριθμό ίνας, χρώμα και κασέτα κόλλησης. Οι στήλες αναγνωρίζονται από το περιεχόμενό
τους (όχι από τη θέση τους). Οι γραμμές του feeder και των splitters δεν αφορούν τις μετρήσεις DIS.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .matching import Cable, Fiber

_BACK = re.compile(r"^\[back:(\d+)\]$", re.I)
_FRONT = re.compile(r"^\[front:(\d+)\]$", re.I)
_TRAY = re.compile(r"^Tr\d+(-[A-Za-z]+\d+)?$", re.I)
_COLOR = re.compile(r"^(\[[A-Z]{2}(/[A-Z]{2})?\]\s*)+$")
_FIBER = re.compile(r"^#(\d+)$")
_CABINET = re.compile(r"Cabinet:\s*(\S+)", re.I)


class ConnectivityError(Exception):
    pass


@dataclass
class Port:
    port: int              # θύρα του patch panel (back:N) = αριθμός της μέτρησης
    cable: str             # π.χ. FPTR1.R02_SCP11<->SDP11_112.1
    fiber: int             # αριθμός ίνας στο καλώδιο (#N)
    color: str             # π.χ. [BL] [OR]
    tray: str = ""         # κασέτα, π.χ. Tr1-b1
    tray_pos: int | None = None   # θέση στην κασέτα
    row: int = 0           # γραμμή του Excel (για τα μηνύματα)

    @property
    def far_end(self) -> str:
        """Το άλλο άκρο του καλωδίου (π.χ. SDP11_112.1)."""
        return self.cable.split("<->")[-1].strip() if "<->" in self.cable else self.cable


@dataclass
class Connectivity:
    cabinet: str
    patch_panel: str
    ports: dict[int, Port] = field(default_factory=dict)
    source: Path | None = None

    def cables(self) -> list[str]:
        return list(dict.fromkeys(p.cable for p in sorted(self.ports.values(), key=lambda p: p.port)))


def _cell(v) -> str:
    return "" if v is None else str(v).strip()


def parse_rows(rows: list[list], source: Path | None = None) -> Connectivity:
    cabinet = ""
    for row in rows[:15]:
        for v in row:
            m = _CABINET.search(_cell(v))
            if m:
                cabinet = m.group(1)
                break
        if cabinet:
            break
    ports: dict[int, Port] = {}
    panels: set[str] = set()
    for r, row in enumerate(rows, 1):
        cells = [_cell(v) for v in row]
        pp = next((i for i, c in enumerate(cells) if c.upper().endswith("_PP") or re.search(r"_PP\d*$", c, re.I)), None)
        if pp is None or pp + 1 >= len(cells) or not _BACK.match(cells[pp + 1]):
            continue
        rest = cells[pp + 2:]
        port = int(_BACK.match(cells[pp + 1]).group(1))
        cable = next((c for c in rest if "<->" in c), "")
        fib = next((int(_FIBER.match(c).group(1)) for c in rest if _FIBER.match(c)), None)
        if not cable or fib is None:
            continue                          # θύρα χωρίς καλώδιο διανομής
        color = next((" ".join(c.split()) for c in rest if _COLOR.match(c)), "")
        tray_i = next((i for i, c in enumerate(rest) if _TRAY.match(c)), None)
        tray = rest[tray_i] if tray_i is not None else ""
        pos = None
        if tray_i is not None:
            near = [rest[j] for j in (tray_i - 1, tray_i + 1) if 0 <= j < len(rest)]
            for c in near:
                m = _FRONT.match(c) or _BACK.match(c)
                if m:
                    pos = int(m.group(1))
                    break
        if port in ports:
            raise ConnectivityError(f"Η θύρα back:{port} εμφανίζεται δύο φορές (γραμμές {ports[port].row} και {r}).")
        panels.add(cells[pp])
        ports[port] = Port(port, cable, fib, color, tray, pos, r)
    if not ports:
        raise ConnectivityError("Δεν βρέθηκαν γραμμές patch panel (…_PP | [back:N] | … | #ίνα | καλώδιο).")
    if len(panels) > 1:
        raise ConnectivityError("Το Excel έχει περισσότερα από ένα patch panel (" + ", ".join(sorted(panels))
                                + "): η αντιστοίχιση αριθμού μέτρησης → θύρα δεν είναι μονοσήμαντη.")
    panel = next(iter(panels))
    if not cabinet:
        cabinet = re.sub(r"_PP\d*$", "", panel, flags=re.I)
    return Connectivity(cabinet, panel, ports, source)


def read_xlsx(path: Path) -> Connectivity:
    try:
        import openpyxl
    except ImportError as e:                  # pragma: no cover
        raise ConnectivityError("Λείπει η βιβλιοθήκη openpyxl.") from e
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as e:
        raise ConnectivityError(f"Δεν διαβάζεται το Excel: {e}") from e
    try:
        rows = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
    finally:
        wb.close()
    return parse_rows(rows, Path(path))


def same_cabinet(cabinet: str, cable_name: str) -> bool:
    a, b = cabinet.casefold().strip(), cable_name.casefold().strip()
    return bool(a) and (a == b or b.startswith(a) or a.startswith(b))


@dataclass
class Match:
    matched: list[tuple[Fiber, Port]]
    no_port: list[Fiber]                 # μετρήσεις χωρίς θύρα στο Excel
    no_sor: list[Port]                   # θύρες χωρίς μέτρηση
    ambiguous: list[Fiber]               # ίδιος αριθμός σε περισσότερες μετρήσεις


def match(conn: Connectivity, cable: Cable) -> Match:
    by_num: dict[int, list[Fiber]] = {}
    for f in cable.sorted_fibers():
        by_num.setdefault(f.number, []).append(f)
    matched, no_port, ambiguous = [], [], []
    for n, fs in by_num.items():
        if len(fs) > 1:
            ambiguous += fs
        elif n in conn.ports:
            matched.append((fs[0], conn.ports[n]))
        else:
            no_port += fs
    no_sor = [p for n, p in sorted(conn.ports.items()) if n not in by_num]
    return Match(matched, no_port, no_sor, ambiguous)


def values_for(conn: Connectivity, port: Port) -> dict[str, str]:
    """Τα στοιχεία που γράφονται στη μέτρηση (fiber_info)."""
    tray = port.tray + (f"/{port.tray_pos}" if port.tray and port.tray_pos is not None else "")
    start = " · ".join(x for x in (conn.cabinet, f"PP back:{port.port}", tray) if x)
    return {"start_location": start, "end_location": port.far_end, "cable_id": port.cable,
            "fiber_id": f"#{port.fiber}", "fiber_color": port.color, "group": port.cable}
