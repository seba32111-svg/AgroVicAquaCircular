"""Exportación de informes hídricos en formato Excel."""
from datetime import timezone
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

DARK = "103C36"
TEAL = "147D72"
PALE = "E8F4EF"
INK = "123B38"


def safe_csv_text(value):
    text = str(value if value is not None else "")
    # Evitar que Excel interprete texto aportado por usuarios como fórmula.
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def put_text(sheet, row, column, value):
    cell = sheet.cell(row, column, str(value if value is not None else ""))
    cell.data_type = "s"
    return cell


def utc_naive(value):
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def banner(sheet, last_col, title, subtitle):
    sheet.sheet_view.showGridLines = False
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=last_col)
    title_cell = sheet.cell(1, 1, title)
    title_cell.font = Font(name="Calibri", size=18, bold=True, color="FFFFFF")
    title_cell.fill = PatternFill("solid", fgColor=DARK)
    title_cell.alignment = Alignment(vertical="center", indent=1)
    sheet.row_dimensions[1].height = 38
    sheet.merge_cells(start_row=2, start_column=1, end_row=2, end_column=last_col)
    subtitle_cell = sheet.cell(2, 1, subtitle)
    subtitle_cell.font = Font(name="Calibri", size=11, color=INK)
    subtitle_cell.alignment = Alignment(vertical="center", indent=1)
    sheet.row_dimensions[2].height = 25


def headers(sheet, labels):
    for column, label in enumerate(labels, 1):
        cell = sheet.cell(4, column, label)
        cell.fill = PatternFill("solid", fgColor=TEAL)
        cell.font = Font(name="Calibri", bold=True, color="FFFFFF")
        cell.alignment = Alignment(vertical="center")
    sheet.row_dimensions[4].height = 25


def build_workbook(balance, events, zones, generated_at):
    book = Workbook()
    summary = book.active
    summary.title = "Resumen hídrico"
    stamp = utc_naive(generated_at).strftime("%d-%m-%Y %H:%M UTC")
    banner(summary, 3, "AgroVic AquaCircular | Balance hídrico",
           "Piloto académico · Exportación: " + stamp)
    headers(summary, ["Indicador", "Resultado", "Unidad"])
    metrics = [
        ("Consumo total", balance["consumo_total_l"], "L"),
        ("Agua de fuente principal", balance["agua_principal_l"], "L"),
        ("Agua reutilizada", balance["agua_reutilizada_l"], "L"),
        ("Agua recuperada", balance["agua_recuperada_l"], "L"),
        ("Sustitución de agua principal", balance["sustitucion_pct"] / 100, "%"),
        ("Ciclos de reúso", balance["ciclos_reutilizacion"], "ciclos"),
    ]
    for row, (label, value, unit) in enumerate(metrics, 5):
        summary.append([label, value, unit])
        for cell in summary[row]:
            cell.font = Font(name="Calibri", color=INK, size=11)
            if row % 2:
                cell.fill = PatternFill("solid", fgColor=PALE)
            cell.alignment = Alignment(vertical="center")
        summary.cell(row, 2).font = Font(name="Calibri", bold=True, color=TEAL, size=13)
        summary.cell(row, 2).number_format = "0.00%" if unit == "%" else ("0" if unit == "ciclos" else "#,##0.00")
        summary.row_dimensions[row].height = 26
    for column, width in {"A": 36, "B": 20, "C": 18}.items():
        summary.column_dimensions[column].width = width
    summary.freeze_panes = "A5"
    summary.merge_cells("A12:C12")
    summary["A12"] = "El balance considera los ciclos cerrados; el historial incluye todos los estados."
    summary["A12"].alignment = Alignment(wrap_text=True, vertical="center")
    summary["A12"].font = Font(name="Calibri", italic=True, color=INK)
    summary.row_dimensions[12].height = 32

    history = book.create_sheet("Historial de riego")
    banner(history, 8, "AgroVic AquaCircular | Historial de riego",
           "Registros del piloto · Fechas en UTC · Más recientes primero")
    headers(history, ["Fecha de inicio (UTC)", "Zona", "Fuente", "Tipo", "Estado",
                      "Volumen (L)", "Motivo", "ID de zona"])
    for row, event in enumerate(events, 5):
        zone_id = str(event.get("zona_id", ""))
        history.cell(row, 1, utc_naive(event.get("iniciado_en"))).number_format = "dd-mm-yyyy hh:mm"
        put_text(history, row, 2, zones.get(zone_id, "Zona eliminada o no disponible"))
        for column, field in ((3, "fuente"), (4, "tipo"), (5, "estado")):
            put_text(history, row, column, str(event.get(field) or "").replace("_", " ").capitalize())
        history.cell(row, 6, float(event.get("volumen_l") or 0)).number_format = "#,##0.00"
        put_text(history, row, 7, event.get("motivo", "")).alignment = Alignment(wrap_text=True, vertical="center")
        put_text(history, row, 8, zone_id)
        history.row_dimensions[row].height = 32
    if history.max_row > 4:
        table = Table(displayName="HistorialRiego", ref=f"A4:H{history.max_row}")
        table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium4", showRowStripes=True,
                                             showFirstColumn=False, showLastColumn=False,
                                             showColumnStripes=False)
        history.add_table(table)
    else:
        history.auto_filter.ref = "A4:H4"
    for column, width in {"A": 24, "B": 33, "C": 18, "D": 17, "E": 25,
                          "F": 17, "G": 55, "H": 29}.items():
        history.column_dimensions[column].width = width
    history.freeze_panes = "C5"
    output = BytesIO()
    book.save(output)
    return output.getvalue()
