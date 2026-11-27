"""Genera un extracto bancario y un mayor contable inventados para conciliar.

Crea en data/:
  extracto_banco.csv   -> lo que dice el banco (fechas valor, conceptos en mayúsculas y recortados)
  mayor_572.csv        -> lo que dice la contabilidad (cuenta 572 Bancos)
  saldos.json          -> saldo inicial y final de cada lado
  verdad.json          -> cómo debería quedar cada movimiento (para los tests)

Todo es ficticio: clientes, proveedores, importes y referencias.
Uso:  python generar_datos.py [carpeta]
"""
from __future__ import annotations

import csv
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

SEMILLA = 7
CLIENTES = ["Distribuciones Llobregat", "Farmacia Can Serra", "Hoteles Mar Daurada", "Supermercados Ribera",
            "Clínica Dental Sants", "Talleres Montjuïc", "Óptica Gràcia", "Bodegas Priorat Nou",
            "Ferretería El Clot", "Academia Poblenou", "Perfumería Lluna", "Construcciones Garraf"]
PROVEEDORES = ["Papelería Montseny", "Logística Delta Ebro", "Tecnosuministros Garraf", "Embalajes del Vallès",
               "Energía Costa Brava", "Telecom Mediterrània", "Seguros Tibidabo", "Limpiezas Besòs"]
SALDO_INICIAL = 48_350.27


def r2(x):
    return round(x + 1e-9, 2)


def recortar(txt: str, n: int = 48) -> str:
    return txt.upper()[:n]


def generar(salida: Path, n_objetivo: int = 2000) -> None:
    rnd = random.Random(SEMILLA)
    salida.mkdir(parents=True, exist_ok=True)
    inicio = date(2026, 9, 1)
    fin = date(2026, 11, 30)
    dias = (fin - inicio).days

    banco, mayor, verdad = [], [], []
    nb = nm = 0

    def add_mayor(fecha, concepto, doc, importe):
        nonlocal nm
        nm += 1
        mid = f"M{nm:05d}"
        mayor.append({"id": mid, "fecha": fecha.isoformat(), "documento": doc, "concepto": concepto,
                      "importe": f"{importe:.2f}"})
        return mid

    def add_banco(fecha, concepto, importe):
        nonlocal nb
        nb += 1
        bid = f"B{nb:05d}"
        banco.append({"id": bid, "fecha_valor": fecha.isoformat(), "concepto": concepto, "importe": f"{importe:.2f}"})
        return bid

    fv = 1200
    fc = 300
    while len(banco) < n_objetivo:
        tipo = rnd.choices(["cobro", "pago", "remesa", "nomina", "comision", "transito", "cobro_menos", "tarjeta"],
                           weights=[50, 33, 4, 0.5, 3.5, 2, 2, 4])[0]
        f = inicio + timedelta(days=rnd.randint(0, dias - 5))
        retraso = timedelta(days=rnd.choice([0, 0, 1, 1, 2, 3]))

        if tipo == "cobro":  # cliente paga una factura citando la referencia (o no)
            fv += 1
            cli = rnd.choice(CLIENTES)
            imp = r2(rnd.uniform(80, 6500))
            doc = f"FV-2026-{fv:05d}"
            m = add_mayor(f, f"Cobro {cli}", doc, imp)
            ref = doc.replace("-", "") if rnd.random() < 0.7 else ""
            b = add_banco(f + retraso, recortar(f"TRANSF DE {cli} {ref}".strip()), imp)
            verdad.append({"banco": [b], "mayor": [m], "estado": "conciliado"})

        elif tipo == "cobro_menos":  # el cliente descuenta una comisión o un abono: llega menos
            fv += 1
            cli = rnd.choice(CLIENTES)
            imp = r2(rnd.uniform(300, 4000))
            doc = f"FV-2026-{fv:05d}"
            m = add_mayor(f, f"Cobro {cli}", doc, imp)
            menos = r2(rnd.choice([12.50, 25.00, 7.90, 40.00]))
            b = add_banco(f + retraso, recortar(f"TRANSF DE {cli} {doc.replace('-', '')}"), r2(imp - menos))
            verdad.append({"banco": [b], "mayor": [m], "estado": "diferencia_importe"})

        elif tipo == "pago":
            fc += 1
            prov = rnd.choice(PROVEEDORES)
            imp = -r2(rnd.uniform(60, 4800))
            doc = f"FC-{fc:05d}"
            m = add_mayor(f, f"Pago {prov}", doc, imp)
            b = add_banco(f + retraso, recortar(f"TRANSFERENCIA A {prov}"), imp)
            verdad.append({"banco": [b], "mayor": [m], "estado": "conciliado"})

        elif tipo == "remesa":  # un cliente paga 3-4 facturas en una sola transferencia
            cli = rnd.choice(CLIENTES)
            ms, total = [], 0.0
            for _ in range(rnd.randint(2, 4)):
                fv += 1
                imp = r2(rnd.uniform(150, 2500))
                total += imp
                ms.append(add_mayor(f - timedelta(days=rnd.randint(0, 2)), f"Cobro {cli}", f"FV-2026-{fv:05d}", imp))
            b = add_banco(f + retraso, recortar(f"TRANSF DE {cli} VARIAS FRAS"), r2(total))
            verdad.append({"banco": [b], "mayor": ms, "estado": "conciliado"})

        elif tipo == "nomina":
            imp = -r2(rnd.uniform(28000, 34000))
            m = add_mayor(f, "Pago nóminas", f"NOM-{f:%m}", imp)
            b = add_banco(f, "TRANSF NOMINAS EMPLEADOS", imp)
            verdad.append({"banco": [b], "mayor": [m], "estado": "conciliado"})

        elif tipo == "comision":  # solo en el banco: falta contabilizar
            concepto, imp = rnd.choice([("COMISION MANTENIMIENTO CUENTA", -15.00), ("COMISION TRANSFERENCIA", -2.50),
                                        ("COMISION EMISION TRANSFERENCIA", -3.95), ("INTERESES ACREEDORES", 1.84),
                                        ("COMISION RENOVACION TPV", -9.00)])
            b = add_banco(f, concepto, imp)
            verdad.append({"banco": [b], "mayor": [], "estado": "solo_banco"})

        elif tipo == "tarjeta":  # cargo de tarjeta sin contabilizar todavía
            comercio, imp = rnd.choice([("COMPRA TARJ GASOLINERA AP7", -r2(rnd.uniform(40, 90))),
                                        ("COMPRA TARJ AMAZON EU", -r2(rnd.uniform(15, 240))),
                                        ("COMPRA TARJ RENFE VIAJEROS", -r2(rnd.uniform(20, 120))),
                                        ("COMPRA TARJ RESTAURANTE", -r2(rnd.uniform(25, 140)))])
            b = add_banco(f, comercio, imp)
            verdad.append({"banco": [b], "mayor": [], "estado": "solo_banco"})

        elif tipo == "transito":  # contabilizado a final de mes, el banco aún no lo ha cargado
            fc += 1
            prov = rnd.choice(PROVEEDORES)
            m = add_mayor(fin - timedelta(days=rnd.randint(0, 2)), f"Pago {prov}", f"FC-{fc:05d}",
                          -r2(rnd.uniform(200, 3000)))
            verdad.append({"banco": [], "mayor": [m], "estado": "solo_mayor"})

    banco.sort(key=lambda x: (x["fecha_valor"], x["id"]))
    mayor.sort(key=lambda x: (x["fecha"], x["id"]))

    saldo_banco = r2(SALDO_INICIAL + sum(float(b["importe"]) for b in banco))
    saldo_mayor = r2(SALDO_INICIAL + sum(float(m["importe"]) for m in mayor))

    with open(salida / "extracto_banco.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "fecha_valor", "concepto", "importe"], delimiter=";")
        w.writeheader()
        for b in banco:
            w.writerow({**b, "importe": b["importe"].replace(".", ",")})  # el banco exporta con coma decimal
    with open(salida / "mayor_572.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "fecha", "documento", "concepto", "importe"])
        w.writeheader()
        w.writerows(mayor)
    (salida / "saldos.json").write_text(json.dumps(
        {"saldo_inicial": SALDO_INICIAL, "saldo_final_banco": saldo_banco, "saldo_final_mayor": saldo_mayor},
        indent=1), encoding="utf-8")
    (salida / "verdad.json").write_text(json.dumps(verdad, indent=1), encoding="utf-8")
    print(f"{len(banco)} movimientos de banco · {len(mayor)} apuntes contables · "
          f"saldo banco {saldo_banco:,.2f} € vs contabilidad {saldo_mayor:,.2f} €")


if __name__ == "__main__":
    generar(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data"))
