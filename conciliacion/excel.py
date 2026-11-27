"""Excel de la conciliación: resumen con el cuadre al céntimo y el detalle de cada partida."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .motor import Resultado

AZUL = "1F4E79"
CAB = PatternFill("solid", fgColor=AZUL)
BLANCA = Font(bold=True, color="FFFFFF")
EUROS = '#,##0.00 "€";[Red]-#,##0.00 "€"'
VERDE = PatternFill("solid", fgColor="E3F4E8")
AMARILLO = PatternFill("solid", fgColor="FFF4D6")
LINEA = Side(style="thin", color="D0D7DE")
METODOS = {"referencia": "Referencia de factura", "importe_fecha": "Importe y fecha",
           "agrupado": "Varias facturas en un pago", "diferencia": "Diferencia de importe"}


def _hoja(wb, titulo, columnas, anchos):
    ws = wb.create_sheet(titulo)
    ws.append(columnas)
    for i, a in enumerate(anchos, 1):
        c = ws.cell(row=1, column=i)
        c.fill, c.font, c.alignment = CAB, BLANCA, Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = a
    ws.row_dimensions[1].height = 28
    ws.freeze_panes = "A2"
    return ws


def _formato(ws, col_fechas=(), col_euros=()):
    for fila in ws.iter_rows(min_row=2):
        for c in fila:
            c.border = Border(bottom=LINEA)
        for i in col_fechas:
            fila[i].number_format = "dd/mm/yyyy"
        for i in col_euros:
            fila[i].number_format = EUROS
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions


def exportar(res: Resultado, estado: dict, n_banco: int, n_mayor: int, salida: Path, segundos: float) -> Path:
    wb = Workbook()
    wr = wb.active
    wr.title = "Resumen"
    wr.column_dimensions["A"].width = 56
    wr.column_dimensions["B"].width = 20
    wr["A1"] = "Conciliación bancaria · cuenta 572"
    wr["A1"].font = Font(bold=True, size=16, color=AZUL)
    wr["A2"] = "Demo con datos inventados · github.com/MingosGit/conciliacion-bancaria"
    wr["A2"].font = Font(italic=True, color="777777")

    n_conc = sum(len(c.banco) for c in res.cruces)
    filas = [
        ("Movimientos del banco", n_banco, None),
        ("Apuntes contables", n_mayor, None),
        ("Movimientos del banco conciliados", n_conc, VERDE),
        ("Tiempo de proceso (segundos)", round(segundos, 2), None),
        None,
        ("CUADRE DE SALDOS", "", "titulo"),
        ("Saldo según el banco", estado["saldo_banco"], None),
        ("Ajuste · movimientos del banco sin contabilizar", estado["menos_solo_banco"], None),
        ("Ajuste · pagos en tránsito (el banco aún no los ha cargado)", estado["mas_solo_mayor"], None),
        ("Ajuste · diferencias de importe en cobros", estado["menos_diferencias"], None),
        ("Saldo del banco ajustado", estado["saldo_explicado"], "total"),
        ("Saldo según contabilidad", estado["saldo_mayor"], "total"),
        ("Diferencia sin explicar", estado["descuadre"], VERDE if estado["descuadre"] == 0 else AMARILLO),
        None,
        ("CÓMO SE HA CONCILIADO", "", "titulo"),
    ] + [(METODOS[m], n, None) for m, n in Counter(c.metodo for c in res.cruces).most_common()] + [
        None,
        ("PENDIENTE DE REVISAR", "", "titulo"),
    ] + [(t, n, AMARILLO) for t, n in Counter(t for _, t, _ in res.solo_banco).most_common()] + [
        ("Pagos en tránsito (contabilizados, no cargados)", len(res.solo_mayor), AMARILLO),
        ("Cobros con diferencia de importe", len(res.diferencias), AMARILLO),
    ]
    fila = 4
    for f in filas:
        if f is None:
            fila += 1
            continue
        k, v, estilo = f
        a, b = wr.cell(row=fila, column=1, value=k), wr.cell(row=fila, column=2, value=v)
        if isinstance(v, float) and "Tiempo" not in k:
            b.number_format = EUROS
        if estilo == "titulo":
            a.font = Font(bold=True, color=AZUL)
        elif estilo == "total":
            a.font = b.font = Font(bold=True)
        elif isinstance(estilo, PatternFill):
            b.fill = estilo
        fila += 1

    wc = _hoja(wb, "Conciliados", ["Fecha banco", "Concepto banco", "Importe banco", "Apuntes contables",
                                   "Documentos", "Importe contable", "Diferencia", "Método"],
               [12, 46, 14, 18, 34, 15, 12, 26])
    for c in sorted(res.cruces, key=lambda x: x.banco[0].fecha):
        b = c.banco[0]
        wc.append([b.fecha, b.concepto, b.importe, ", ".join(m.id for m in c.mayor),
                   ", ".join(m.documento for m in c.mayor), sum(m.cent for m in c.mayor) / 100,
                   c.diferencia_cent / 100 or None, METODOS[c.metodo]])
        if c.diferencia_cent:
            for cell in wc[wc.max_row]:
                cell.fill = AMARILLO
    _formato(wc, (0,), (2, 5, 6))

    wb_ = _hoja(wb, "Solo en el banco", ["Fecha", "Concepto", "Importe", "Tipo", "Cuenta propuesta"],
                [12, 42, 13, 36, 42])
    for m, tipo, cuenta in res.solo_banco:
        wb_.append([m.fecha, m.concepto, m.importe, tipo, cuenta])
    _formato(wb_, (0,), (2,))

    wm = _hoja(wb, "Solo en contabilidad", ["Fecha", "Documento", "Concepto", "Importe", "Qué pasa"],
               [12, 16, 34, 13, 46])
    for m in res.solo_mayor:
        wm.append([m.fecha, m.documento, m.concepto, m.importe, "Pago en tránsito: el banco aún no lo ha cargado"])
    _formato(wm, (0,), (3,))

    wa = _hoja(wb, "Asientos propuestos", ["Fecha", "Cuenta", "Concepto", "Debe", "Haber"], [12, 44, 42, 13, 13])
    for m, tipo, cuenta in res.solo_banco:
        imp = abs(m.importe)
        if m.cent < 0:
            wa.append([m.fecha, cuenta, m.concepto, imp, None])
            wa.append([m.fecha, "572 Bancos", m.concepto, None, imp])
        else:
            wa.append([m.fecha, "572 Bancos", m.concepto, imp, None])
            wa.append([m.fecha, cuenta, m.concepto, None, imp])
    for c in res.diferencias:
        b, m = c.banco[0], c.mayor[0]
        if c.diferencia_cent < 0:  # llegó de menos: gasto (o reclamar al cliente)
            wa.append([b.fecha, "626 Servicios bancarios / 430 Clientes (revisar)", f"Diferencia {m.documento}",
                       -c.diferencia_cent / 100, None])
            wa.append([b.fecha, "430 Clientes", f"Diferencia {m.documento}", None, -c.diferencia_cent / 100])
    _formato(wa, (0,), (3, 4))
    m = wa.max_row
    wa.append(["", "", "Sumas (deben cuadrar)", f"=SUM(D2:D{m})", f"=SUM(E2:E{m})"])
    for i in (3, 4, 5):
        wa.cell(row=wa.max_row, column=i).font = Font(bold=True)
        wa.cell(row=wa.max_row, column=i).number_format = EUROS

    salida.parent.mkdir(parents=True, exist_ok=True)
    wb.save(salida)
    return salida
