"""Concilia el extracto del banco con el mayor contable y genera el Excel.

Uso:
    python conciliar.py                                   # datos de ejemplo de data/
    python conciliar.py --banco extracto.csv --mayor mayor.csv --saldo-inicial 48350.27 -o conciliacion.xlsx
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from conciliacion.excel import exportar
from conciliacion.motor import conciliar, estado_conciliacion, leer_banco, leer_mayor


def eur(x: float) -> str:
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def main() -> None:
    ap = argparse.ArgumentParser(description="Conciliación bancaria en un clic")
    ap.add_argument("--banco", default="data/extracto_banco.csv", type=Path)
    ap.add_argument("--mayor", default="data/mayor_572.csv", type=Path)
    ap.add_argument("--saldo-inicial", type=float, default=None)
    ap.add_argument("-o", "--salida", default="salida/conciliacion.xlsx", type=Path)
    args = ap.parse_args()

    saldo_ini = args.saldo_inicial
    if saldo_ini is None:
        ruta = args.banco.parent / "saldos.json"
        saldo_ini = json.loads(ruta.read_text())["saldo_inicial"] if ruta.exists() else 0.0

    t0 = time.perf_counter()
    banco, mayor = leer_banco(args.banco), leer_mayor(args.mayor)
    res = conciliar(banco, mayor, saldo_ini)
    estado = estado_conciliacion(res, banco, mayor)
    segundos = time.perf_counter() - t0
    ruta = exportar(res, estado, len(banco), len(mayor), args.salida, segundos)

    conc = sum(len(c.banco) for c in res.cruces)
    print(f"{len(banco)} movimientos del banco y {len(mayor)} apuntes contables en {segundos:.2f} s")
    print(f"  ✔ {conc} conciliados ({conc / len(banco):.1%})")
    print(f"  ⚠ {len(res.solo_banco)} solo en el banco (comisiones, tarjeta…) · "
          f"{len(res.solo_mayor)} pagos en tránsito · {len(res.diferencias)} cobros con diferencia")
    print(f"Saldo banco {eur(estado['saldo_banco'])} · contabilidad {eur(estado['saldo_mayor'])} · "
          f"sin explicar: {eur(estado['descuadre'])}")
    print(f"Excel: {ruta}")


if __name__ == "__main__":
    main()
