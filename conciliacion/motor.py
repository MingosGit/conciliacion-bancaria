"""Motor de conciliación: cruza el extracto del banco con el mayor de la cuenta 572.

Pasadas, de la más segura a la menos:
  1. Referencia: el concepto del banco cita la factura (FV2026xxxxx).
  2. Importe y fecha: mismo importe y fecha valor entre 0 y 5 días después del apunte.
  3. Agrupados: una transferencia que paga varias facturas del mismo cliente.
  4. Diferencias: mismo cliente y fechas, pero el importe no coincide del todo.
Lo que queda se clasifica (comisiones, intereses, tarjeta, pagos en tránsito)
y se explica la diferencia de saldos al céntimo.
"""
from __future__ import annotations

import csv
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path

VENTANA_DIAS = 5
MAX_AGRUPADOS = 5
TOLERANCIA_DIFERENCIA = 0.05  # hasta un 5 % se considera "diferencia de importe", no otro movimiento


@dataclass
class MovBanco:
    id: str
    fecha: date
    concepto: str
    cent: int  # importe en céntimos (sin errores de coma flotante)

    @property
    def importe(self) -> float:
        return self.cent / 100


@dataclass
class Apunte:
    id: str
    fecha: date
    documento: str
    concepto: str
    cent: int

    @property
    def importe(self) -> float:
        return self.cent / 100


@dataclass
class Cruce:
    banco: list[MovBanco]
    mayor: list[Apunte]
    metodo: str            # referencia · importe_fecha · agrupado · diferencia
    diferencia_cent: int = 0


@dataclass
class Resultado:
    cruces: list[Cruce] = field(default_factory=list)
    solo_banco: list[tuple[MovBanco, str, str]] = field(default_factory=list)  # (mov, tipo, cuenta propuesta)
    solo_mayor: list[Apunte] = field(default_factory=list)
    saldo_inicial: float = 0.0

    @property
    def diferencias(self) -> list[Cruce]:
        return [c for c in self.cruces if c.diferencia_cent]


def a_cent(txt: str) -> int:
    txt = txt.strip().replace(" ", "")
    if "," in txt and "." in txt:
        txt = txt.replace(".", "").replace(",", ".") if txt.rfind(",") > txt.rfind(".") else txt.replace(",", "")
    else:
        txt = txt.replace(",", ".")
    return round(float(txt) * 100)


def normalizar(txt: str) -> str:
    txt = unicodedata.normalize("NFKD", txt).encode("ascii", "ignore").decode().upper()
    for ruido in ("TRANSFERENCIA A", "TRANSF DE", "VARIAS FRAS", "COBRO", "PAGO"):
        txt = txt.replace(ruido, " ")
    txt = re.sub(r"FV-?2026-?\d+", " ", txt)
    return re.sub(r"\s+", " ", txt).strip()


def parecido(a: str, b: str) -> float:
    a, b = normalizar(a), normalizar(b)
    if not a or not b:
        return 0.0
    if a.startswith(b) or b.startswith(a):  # el banco recorta los nombres largos
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def leer_banco(ruta: Path) -> list[MovBanco]:
    with open(ruta, encoding="utf-8") as fh:
        return [MovBanco(r["id"], date.fromisoformat(r["fecha_valor"]), r["concepto"], a_cent(r["importe"]))
                for r in csv.DictReader(fh, delimiter=";")]


def leer_mayor(ruta: Path) -> list[Apunte]:
    with open(ruta, encoding="utf-8") as fh:
        return [Apunte(r["id"], date.fromisoformat(r["fecha"]), r["documento"], r["concepto"], a_cent(r["importe"]))
                for r in csv.DictReader(fh)]


def clasificar(m: MovBanco) -> tuple[str, str]:
    c = m.concepto.upper()
    if "INTERES" in c:
        return "Intereses", "769 Otros ingresos financieros"
    if "COMISION" in c:
        return "Comisión bancaria", "626 Servicios bancarios"
    if "TARJ" in c:
        return "Compra con tarjeta (falta justificante)", "629 Otros servicios · pendiente de factura"
    return "Sin identificar", "555 Partidas pendientes de aplicación"


def conciliar(banco: list[MovBanco], mayor: list[Apunte], saldo_inicial: float = 0.0) -> Resultado:
    res = Resultado(saldo_inicial=saldo_inicial)
    libres_b = {b.id: b for b in banco}
    libres_m = {m.id: m for m in mayor}
    por_doc = {m.documento.replace("-", ""): m for m in mayor}

    def cruzar(bs, ms, metodo, dif=0):
        res.cruces.append(Cruce(bs, ms, metodo, dif))
        for b in bs:
            libres_b.pop(b.id, None)
        for m in ms:
            libres_m.pop(m.id, None)

    def en_ventana(b: MovBanco, m: Apunte, antes=0) -> bool:
        return -antes <= (b.fecha - m.fecha).days <= VENTANA_DIAS

    # 1. Referencia de factura en el concepto
    for b in list(libres_b.values()):
        for ref in re.findall(r"FV2026\d{5}", b.concepto):
            m = por_doc.get(ref)
            if m and m.id in libres_m:
                dif = b.cent - m.cent
                if dif == 0:
                    cruzar([b], [m], "referencia")
                elif abs(dif) <= 0.5 * abs(m.cent):  # cita la factura: es esa, aunque llegue de menos
                    cruzar([b], [m], "diferencia", dif)
                break

    # 2. Mismo importe y fecha cercana (si hay empate, decide el nombre y luego la fecha)
    por_importe: dict[int, list[Apunte]] = {}
    for m in libres_m.values():
        por_importe.setdefault(m.cent, []).append(m)
    for b in sorted(libres_b.values(), key=lambda x: x.fecha):
        cands = [m for m in por_importe.get(b.cent, []) if m.id in libres_m and en_ventana(b, m)]
        if not cands:
            continue
        mejor = max(cands, key=lambda m: (parecido(b.concepto, m.concepto), -abs((b.fecha - m.fecha).days)))
        cruzar([b], [mejor], "importe_fecha")

    # 3. Una transferencia que paga varias facturas del mismo cliente
    for b in list(libres_b.values()):
        cands = [m for m in libres_m.values()
                 if (m.cent > 0) == (b.cent > 0) and en_ventana(b, m, antes=1) and parecido(b.concepto, m.concepto) > 0.8]
        cands = sorted(cands, key=lambda m: abs((b.fecha - m.fecha).days))[:14]
        hecho = False
        for k in range(2, MAX_AGRUPADOS + 1):
            for combo in combinations(cands, k):
                if sum(m.cent for m in combo) == b.cent:
                    cruzar([b], list(combo), "agrupado")
                    hecho = True
                    break
            if hecho:
                break

    # 4. Mismo cliente y fecha, pero importe algo distinto
    for b in list(libres_b.values()):
        cands = [m for m in libres_m.values() if (m.cent > 0) == (b.cent > 0) and en_ventana(b, m)
                 and parecido(b.concepto, m.concepto) > 0.8
                 and abs(b.cent - m.cent) <= TOLERANCIA_DIFERENCIA * abs(m.cent)]
        if cands:
            m = min(cands, key=lambda m: abs(b.cent - m.cent))
            cruzar([b], [m], "diferencia", b.cent - m.cent)

    res.solo_banco = [(b, *clasificar(b)) for b in sorted(libres_b.values(), key=lambda x: x.fecha)]
    res.solo_mayor = sorted(libres_m.values(), key=lambda x: x.fecha)
    return res


def estado_conciliacion(res: Resultado, banco: list[MovBanco], mayor: list[Apunte]) -> dict:
    """Saldo según banco ± partidas pendientes = saldo según contabilidad."""
    saldo_banco = round(res.saldo_inicial * 100) + sum(b.cent for b in banco)
    saldo_mayor = round(res.saldo_inicial * 100) + sum(m.cent for m in mayor)
    solo_banco = sum(b.cent for b, _, _ in res.solo_banco)
    solo_mayor = sum(m.cent for m in res.solo_mayor)
    difs = sum(c.diferencia_cent for c in res.cruces)
    explicado = saldo_banco - solo_banco + solo_mayor - difs
    return {
        "saldo_banco": saldo_banco / 100,
        "menos_solo_banco": -solo_banco / 100,
        "mas_solo_mayor": solo_mayor / 100,
        "menos_diferencias": -difs / 100,
        "saldo_explicado": explicado / 100,
        "saldo_mayor": saldo_mayor / 100,
        "descuadre": (explicado - saldo_mayor) / 100,
    }
