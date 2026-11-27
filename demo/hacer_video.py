"""Genera demo/demo.mp4 (1080x1080) y demo/demo.gif a partir de una ejecución real.

Necesita ffmpeg.  Uso:  python demo/hacer_video.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from conciliacion.motor import conciliar, estado_conciliacion, leer_banco, leer_mayor  # noqa: E402

S, FPS = 1080, 30
FONDO, TARJETA, TEXTO, GRIS = (13, 17, 28), (24, 31, 48), (241, 245, 249), (148, 163, 184)
VERDE, ROJO, AZUL, AMARILLO = (52, 211, 153), (248, 113, 113), (96, 165, 250), (251, 191, 36)
F = "/usr/share/fonts/opentype/inter/Inter-{}.otf"


def fuente(peso, tam):
    try:
        return ImageFont.truetype(F.format(peso), tam)
    except OSError:
        return ImageFont.truetype("DejaVuSans.ttf", tam)


def eur(x: float) -> str:
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def limpio(concepto: str, n: int) -> str:
    import re
    c = re.sub(r"\s*FV\d+", "", concepto).title().replace(" De ", " de ").replace(" A ", " a ")
    return c.replace("Transf de", "Transf. de")[:n]


def centrado(d, y, txt, f, color=TEXTO):
    d.text(((S - d.textlength(txt, font=f)) / 2, y), txt, font=f, fill=color)


def derecha(d, x, y, txt, f, color=TEXTO):
    d.text((x - d.textlength(txt, font=f), y), txt, font=f, fill=color)


def main():
    data = RAIZ / "data"
    t0 = time.perf_counter()
    banco, mayor = leer_banco(data / "extracto_banco.csv"), leer_mayor(data / "mayor_572.csv")
    res = conciliar(banco, mayor, json.loads((data / "saldos.json").read_text())["saldo_inicial"])
    est = estado_conciliacion(res, banco, mayor)
    seg = time.perf_counter() - t0

    frames = []
    peq, mono = fuente("Regular", 21), fuente("Medium", 21)

    def lienzo():
        im = Image.new("RGB", (S, S), FONDO)
        return im, ImageDraw.Draw(im)

    def columnas(d, k, desplaz):
        d.text((50, 250), "Extracto del banco", font=fuente("Bold", 30), fill=AZUL)
        d.text((50, 290), f"{len(banco):,} movimientos".replace(",", "."), font=peq, fill=GRIS)
        d.text((570, 250), "Contabilidad (572)", font=fuente("Bold", 30), fill=AMARILLO)
        d.text((570, 290), f"{len(mayor):,} apuntes".replace(",", "."), font=peq, fill=GRIS)
        for j in range(18):
            i = (j + desplaz) % len(banco)
            y = 340 + j * 38
            b, m = banco[i], mayor[i]
            d.text((50, y), limpio(b.concepto, 24), font=peq, fill=TEXTO)
            derecha(d, 510, y, eur(b.importe), mono, ROJO if b.cent < 0 else TEXTO)
            d.text((570, y), m.concepto[:22], font=peq, fill=TEXTO)
            derecha(d, 1030, y, eur(m.importe), mono, ROJO if m.cent < 0 else TEXTO)

    # Escena 1: las dos listas que no cuadran
    for k in range(int(3.8 * FPS)):
        im, d = lienzo()
        centrado(d, 70, "Fin de mes: conciliar el banco", fuente("Bold", 54))
        centrado(d, 145, f"Diferencia: {eur(est['saldo_banco'] - est['saldo_mayor'])}", fuente("Bold", 40), ROJO)
        columnas(d, k, k // 2)
        frames.append(im)
    base = frames[-1]

    # Escena 2: la pregunta
    for k in range(int(2.8 * FPS)):
        im = Image.blend(base, Image.new("RGB", (S, S), FONDO), 0.85 * ease(k / 15))
        d = ImageDraw.Draw(im)
        a = ease((k - 8) / 12)
        if a > 0:
            centrado(d, 430, "¿Cuántas horas te cuesta", fuente("Bold", 58), tuple(int(c * a) for c in TEXTO))
            centrado(d, 505, "cuadrarlo a mano?", fuente("Bold", 58), tuple(int(c * a) for c in AMARILLO))
        frames.append(im)

    # Escena 3: el cruce, pasada a pasada
    nombres = {"referencia": "Por referencia de factura", "importe_fecha": "Por importe y fecha",
               "agrupado": "Varias facturas en un pago", "diferencia": "Cobros que llegan de menos"}
    orden = ["referencia", "importe_fecha", "agrupado", "diferencia"]
    cuenta = Counter(c.metodo for c in res.cruces)
    ejemplos = {m: [c for c in res.cruces if c.metodo == m][:8] for m in orden}
    dur = 2.4
    total = 0
    for paso, metodo in enumerate(orden):
        for k in range(int(dur * FPS)):
            im, d = lienzo()
            t = k / (dur * FPS)
            hechos = sum(cuenta[m] for m in orden[:paso]) + int(cuenta[metodo] * ease(t * 1.4))
            total = hechos
            d.text((50, 50), "Cruzando…", font=fuente("Bold", 44), fill=TEXTO)
            derecha(d, 1030, 52, f"{sum(len(c.banco) for c in res.cruces if orden.index(c.metodo) < paso) + int(sum(len(c.banco) for c in res.cruces if c.metodo == metodo) * ease(t * 1.4))}/{len(banco)}",
                    fuente("Bold", 44), VERDE)
            for j, m in enumerate(orden):
                y = 140 + j * 52
                col = VERDE if j < paso else (TEXTO if j == paso else (60, 70, 90))
                d.text((50, y), ("✓ " if j < paso else "→ " if j == paso else "   ") + nombres[m], font=fuente("Medium", 30), fill=col)
                if j <= paso:
                    n = cuenta[m] if j < paso else int(cuenta[m] * ease(t * 1.4))
                    derecha(d, 1030, y, str(n), fuente("Bold", 30), col)
            # ejemplos de cruces del paso actual
            d.rounded_rectangle((40, 380, S - 40, 1030), 16, fill=TARJETA)
            d.text((60, 395), "BANCO", font=fuente("Bold", 20), fill=AZUL)
            d.text((600, 395), "CONTABILIDAD", font=fuente("Bold", 20), fill=AMARILLO)
            for j, c in enumerate(ejemplos[metodo]):
                a = ease((k - j * 4) / 8)
                if a <= 0:
                    continue
                y = 440 + j * 72
                b = c.banco[0]
                d.text((60, y), limpio(b.concepto, 32), font=peq, fill=TEXTO)
                derecha(d, 470, y + 28, eur(b.importe), mono, TEXTO)
                d.line((485, y + 20, 585, y + 20), fill=VERDE if not c.diferencia_cent else AMARILLO, width=3)
                docs = ", ".join(m.documento for m in c.mayor)
                d.text((600, y), docs[:34], font=peq, fill=TEXTO)
                importe_m = sum(m.cent for m in c.mayor) / 100
                txt = eur(importe_m) + (f"  ({eur(c.diferencia_cent / 100)})" if c.diferencia_cent else "")
                derecha(d, 1020, y + 28, txt, mono, AMARILLO if c.diferencia_cent else TEXTO)
            frames.append(im)

    # Escena 4: el cuadre
    filas = [("Saldo según el banco", est["saldo_banco"], TEXTO),
             ("Movimientos sin contabilizar", est["menos_solo_banco"], GRIS),
             ("Pagos en tránsito", est["mas_solo_mayor"], GRIS),
             ("Cobros que llegaron de menos", est["menos_diferencias"], GRIS),
             ("Saldo según contabilidad", est["saldo_mayor"], TEXTO)]
    for k in range(int(6 * FPS)):
        im, d = lienzo()
        centrado(d, 70, f"{len(banco):,} movimientos en {seg:.2f} s".replace(",", "X").replace(".", ",").replace("X", "."),
                 fuente("Bold", 44), AMARILLO)
        for j, (txt, v, col) in enumerate(filas):
            if k < 6 + j * 7:
                continue
            y = 200 + j * 78
            if j == 4:
                d.line((80, y - 18, 1000, y - 18), fill=GRIS, width=2)
            d.text((80, y), txt, font=fuente("Bold" if j in (0, 4) else "Medium", 34), fill=col)
            signo = "" if j in (0, 4) else ("+ " if v >= 0 else "− ")
            derecha(d, 1000, y, signo + eur(abs(v) if j not in (0, 4) else v), fuente("Bold", 34), col)
        if k > 50:
            a = ease((k - 50) / 12)
            d.rounded_rectangle((140, 660, 940, 880), 24, fill=TARJETA)
            centrado(d, 690, "Diferencia sin explicar", fuente("Medium", 36), GRIS)
            centrado(d, 750, eur(est["descuadre"]), fuente("Bold", 96), tuple(int(c * a) for c in VERDE))
        frames.append(im)

    # Escena 5: cierre
    for k in range(int(5 * FPS)):
        im, d = lienzo()
        centrado(d, 170, "Y sale un Excel con:", fuente("Bold", 54))
        items = [f"{sum(len(c.banco) for c in res.cruces)} movimientos conciliados",
                 f"{len(res.solo_banco)} sin contabilizar, con su asiento propuesto",
                 f"{len(res.solo_mayor)} pagos en tránsito",
                 f"{len(res.diferencias)} cobros que llegaron de menos"]
        for j, it in enumerate(items):
            if k > 6 + j * 7:
                centrado(d, 280 + j * 64, "✓  " + it, fuente("Medium", 36), VERDE)
        if k > 40:
            centrado(d, 600, "Python · datos inventados · código en GitHub", peq, GRIS)
            centrado(d, 650, "github.com/MingosGit/conciliacion-bancaria", fuente("Medium", 30), AZUL)
            centrado(d, 800, "josecrub.com", fuente("Bold", 44), TEXTO)
            centrado(d, 865, "josecandonrubio@gmail.com", fuente("Medium", 32), GRIS)
        frames.append(im)

    tmp = Path(tempfile.mkdtemp())
    for i, fr in enumerate(frames):
        fr.save(tmp / f"f{i:05d}.png")
    out = RAIZ / "demo"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", str(tmp / "f%05d.png"),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                    str(out / "demo.mp4")], check=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(out / "demo.mp4"), "-vf",
                    "fps=12,scale=540:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse",
                    str(out / "demo.gif")], check=True)
    print(f"{len(frames)} fotogramas · {len(frames) / FPS:.1f} s")


if __name__ == "__main__":
    main()
