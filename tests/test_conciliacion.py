import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import generar_datos  # noqa: E402
from conciliacion.excel import exportar  # noqa: E402
from conciliacion.motor import a_cent, conciliar, estado_conciliacion, leer_banco, leer_mayor, parecido  # noqa: E402


@pytest.fixture(scope="module")
def caso(tmp_path_factory):
    d = tmp_path_factory.mktemp("data")
    generar_datos.generar(d)
    banco, mayor = leer_banco(d / "extracto_banco.csv"), leer_mayor(d / "mayor_572.csv")
    saldos = json.loads((d / "saldos.json").read_text())
    res = conciliar(banco, mayor, saldos["saldo_inicial"])
    return banco, mayor, saldos, json.loads((d / "verdad.json").read_text()), res


def test_cuadra_al_centimo(caso):
    banco, mayor, saldos, _, res = caso
    e = estado_conciliacion(res, banco, mayor)
    assert e["saldo_banco"] == pytest.approx(saldos["saldo_final_banco"], abs=0.001)
    assert e["saldo_mayor"] == pytest.approx(saldos["saldo_final_mayor"], abs=0.001)
    assert e["descuadre"] == 0


def test_cada_movimiento_acaba_donde_debe(caso):
    *_, verdad, res = caso
    cruces = {tuple(sorted(b.id for b in c.banco)): (sorted(m.id for m in c.mayor), bool(c.diferencia_cent))
              for c in res.cruces}
    solo_banco = {b.id for b, _, _ in res.solo_banco}
    solo_mayor = {m.id for m in res.solo_mayor}
    for g in verdad:
        if g["estado"] == "solo_banco":
            assert g["banco"][0] in solo_banco, g
        elif g["estado"] == "solo_mayor":
            assert g["mayor"][0] in solo_mayor, g
        else:
            assert cruces[tuple(sorted(g["banco"]))] == (sorted(g["mayor"]), g["estado"] == "diferencia_importe"), g


def test_ningun_movimiento_se_usa_dos_veces(caso):
    banco, mayor, *_, res = caso
    usados_b = [b.id for c in res.cruces for b in c.banco] + [b.id for b, _, _ in res.solo_banco]
    usados_m = [m.id for c in res.cruces for m in c.mayor] + [m.id for m in res.solo_mayor]
    assert sorted(usados_b) == sorted(b.id for b in banco)
    assert sorted(usados_m) == sorted(m.id for m in mayor)


def test_excel(caso, tmp_path):
    from openpyxl import load_workbook
    banco, mayor, _, _, res = caso
    ruta = exportar(res, estado_conciliacion(res, banco, mayor), len(banco), len(mayor), tmp_path / "c.xlsx", 0.1)
    wb = load_workbook(ruta)
    assert wb.sheetnames == ["Resumen", "Conciliados", "Solo en el banco", "Solo en contabilidad", "Asientos propuestos"]
    filas = [r for r in wb["Asientos propuestos"].iter_rows(min_row=2, values_only=True) if r[0]]
    assert round(sum(r[3] or 0 for r in filas), 2) == round(sum(r[4] or 0 for r in filas), 2)


@pytest.mark.parametrize("txt,cent", [("1.234,56", 123456), ("-3,95", -395), ("1234.56", 123456), ("4883,59", 488359)])
def test_importes(txt, cent):
    assert a_cent(txt) == cent


def test_nombres_recortados_por_el_banco():
    assert parecido("TRANSFERENCIA A EMBALAJES DEL VALL", "Pago Embalajes del Vallès") == 1.0
    assert parecido("TRANSF DE ÓPTICA GRÀCIA FV202601599", "Cobro Óptica Gràcia") == 1.0
    assert parecido("TRANSF DE FARMACIA CAN SERRA", "Cobro Talleres Montjuïc") < 0.6
