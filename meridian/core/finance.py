from functools import lru_cache

"""Financial plan and actuals. All values in integer grosze."""

import re
from collections import defaultdict
from decimal import Decimal
from io import BytesIO
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

HEADER = ("Miesiąc", "Dział", "Kategoria", "Plan PLN", "Wykonanie PLN")
REVENUE = "Przychody"
COST = "Koszty"
LIMIT = 2_000_000


@lru_cache(maxsize=1)
def demo():
    wb = Workbook()
    ws = wb.active
    ws.title = "Dane"
    ws.append(HEADER)
    # Pairs of actual revenue and cost in thousands of PLN.
    figures = {
        "Doradztwo": [(114, 73), (118, 74), (122, 76), (121, 79), (130, 83), (143, 82)],
        "Technologia": [
            (141, 90),
            (147, 93),
            (150, 100),
            (164, 105),
            (166, 107),
            (185, 106),
        ],
        "Operacje": [(86, 68), (88, 71), (95, 75), (93, 78), (101, 84), (104, 91)],
    }
    for i in range(6):
        for j, (dept, pairs) in enumerate(figures.items()):
            for k, kind in enumerate((REVENUE, COST)):
                plan = (
                    ([110, 140, 90][j] + 5 * i) if k == 0 else ([72, 90, 66][j] + 3 * i)
                )
                ws.append(
                    [f"2026-{i + 1:02d}", dept, kind, plan * 1000, pairs[i][k] * 1000]
                )
    for key, width in zip("ABCDE", (17, 24, 21, 21, 24), strict=True):
        ws.column_dimensions[key].width = width
    for row in ws:
        for cell in row:
            first = cell.row == 1
            cell.font = Font(
                name="Calibri", bold=first, color="FFFFFF" if first else "184C9C"
            )
            cell.fill = PatternFill(
                "solid",
                fgColor="19334B" if first else ("EFF5FC" if cell.row % 2 else "FFFFFF"),
            )
            if not first and cell.column > 3:
                cell.number_format = "#,##0.00"
            cell.alignment = Alignment(vertical="center")
    ws.freeze_panes = "C2"
    ws.sheet_view.showGridLines = False
    ws.auto_filter.ref = ws.dimensions
    ws.row_dimensions[1].height = 28
    data = BytesIO()
    wb.save(data)
    return data.getvalue()


def amount(v, n):
    if type(v) not in (int, float) or not 0 <= v <= 1_000_000_000:
        raise ValueError(f"Wiersz {n} · kwota musi być liczbą od 0 do 1 mld.")
    cents = Decimal(str(v)) * 100
    if cents != int(cents):
        raise ValueError(f"Wiersz {n} · maksymalnie 2 miejsca dziesiętne.")
    return int(cents)


def read(raw):
    if len(raw) > LIMIT:
        raise ValueError("Maksymalny rozmiar to 2 MB.")
    try:
        with ZipFile(BytesIO(raw)) as z:
            if (
                len(z.infolist()) > 100
                or sum(x.file_size for x in z.infolist()) > 12_000_000
                or any(x.endswith("vbaProject.bin") for x in z.namelist())
            ):
                raise ValueError
        wb = load_workbook(
            BytesIO(raw), read_only=True, data_only=False, keep_links=False
        )
    except Exception as exc:
        raise ValueError(
            "Wybierz prawidłowy plik XLSX bez makr, do 12 MB po rozpakowaniu."
        ) from exc
    groups = defaultdict(dict)
    try:
        if "Dane" not in wb.sheetnames:
            raise ValueError("Brakuje arkusza Dane.")
        ws = wb["Dane"]
        ws.reset_dimensions()
        rows = ws.iter_rows(values_only=True)
        if next(rows, None) != HEADER:
            raise ValueError("Nagłówki muszą być zgodne ze wzorem. Pobierz przykład.")
        for n, row in enumerate(rows, 2):
            if n > 3001:
                raise ValueError("Limit to 3000 wierszy danych.")
            if all(x is None for x in row):
                continue
            if len(row) != 5:
                raise ValueError(f"Wiersz {n} · wymagane jest pięć pól.")
            month, dept, kind, plan, actual = row
            if not isinstance(month, str) or not re.fullmatch(
                r"[0-9]{4}-(0[1-9]|1[0-2])", month
            ):
                raise ValueError(f"Wiersz {n} · miesiąc jako tekst RRRR-MM.")
            if (
                not isinstance(dept, str)
                or not re.fullmatch(r"[^=+@\-\s][^\n\r]{0,39}", dept)
                or dept != dept.strip()
            ):
                raise ValueError(f"Wiersz {n} · sprawdź nazwę działu.")
            if kind not in (REVENUE, COST):
                raise ValueError(f"Wiersz {n} · użyj Przychody lub Koszty.")
            group = groups[month, dept]
            if kind in group:
                raise ValueError(
                    f"Wiersz {n} · powtórzona kategoria dla tego działu i miesiąca."
                )
            group[kind] = (amount(plan, n), amount(actual, n), n)
    finally:
        wb.close()
    if not groups:
        raise ValueError("Brak danych.")
    if len({d for m, d in groups}) > 30 or len({m for m, d in groups}) > 24:
        raise ValueError("Limit to 30 działów i 24 miesiące.")
    records = []
    for (m, d), g in sorted(groups.items()):
        if len(g) != 2:
            raise ValueError(f"{m} · {d} · wymagane są przychody i koszty.")
        pr, ar, r = g[REVENUE]
        pc, ac, c = g[COST]
        records.append(
            {
                "month": m,
                "dept": d,
                "pr": pr,
                "ar": ar,
                "pc": pc,
                "ac": ac,
                "rows": [r, c],
            }
        )
    return records


def totals(rows):
    t = {k: sum(r[k] for r in rows) for k in ("pr", "ar", "pc", "ac")}
    t["plan"] = t["pr"] - t["pc"]
    t["actual"] = t["ar"] - t["ac"]
    t["delta"] = t["actual"] - t["plan"]
    t["cost_gap"] = t["ac"] - t["pc"]
    t["sales_gap"] = t["ar"] - t["pr"]
    return t


def money(n):
    return ("−" if n < 0 else "") + f"{abs(n) // 100:,},{abs(n) % 100:02d} zł".replace(
        ",", " ", max(0, f"{abs(n) // 100:,}".count(","))
    )


def analyze(records, month="", dept=""):
    months = sorted({r["month"] for r in records})
    depts = sorted({r["dept"] for r in records})
    rows = [
        r
        for r in records
        if (not month or r["month"] == month) and (not dept or r["dept"] == dept)
    ]
    if not rows:
        raise ValueError("Brak danych dla tego zakresu. Zmień filtry.")

    def group(key):
        return [
            dict(name=v, **totals([r for r in rows if r[key] == v]))
            for v in sorted({r[key] for r in rows})
        ]

    t = totals(rows)
    by_dept = group("dept")
    worst = min(by_dept, key=lambda d: d["delta"])
    note = f"Wynik wyniósł {money(t['actual'])}. Odchylenie od planu to {money(t['delta'])}. "
    note += f"Przychody względem planu: {money(t['sales_gap'])}. Koszty względem planu: {money(t['cost_gap'])}. "
    note += (
        f"Największe ujemne odchylenie wyniku ma dział {worst['name']} ({money(worst['delta'])})."
        if worst["delta"] < 0
        else "Każdy dział osiągnął lub przekroczył plan wyniku."
    )
    missing = (1 if month else len(months)) * (1 if dept else len(depts)) - len(rows)
    return {
        "total": t,
        "months": months,
        "depts": depts,
        "by_month": group("month"),
        "by_dept": by_dept,
        "rows": rows,
        "note": note,
        "missing": missing,
    }
