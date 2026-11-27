# Conciliación bancaria en un clic

![Demo](demo/demo.gif)

Le das el extracto del banco y el mayor de la cuenta 572, y en menos de un segundo te dice qué cuadra, qué no y por qué, hasta dejar la diferencia de saldos explicada al céntimo.

```
$ python conciliar.py
2000 movimientos del banco y 2070 apuntes contables en 0.06 s
  ✔ 1855 conciliados (92.8%)
  ⚠ 145 solo en el banco (comisiones, tarjeta…) · 50 pagos en tránsito · 41 cobros con diferencia
Saldo banco 1.703.997,08 € · contabilidad 1.635.934,20 € · sin explicar: 0,00 €
Excel: salida/conciliacion.xlsx
```

## Cómo cruza

De la pasada más segura a la menos:

1. **Referencia**: el concepto del banco cita la factura (`TRANSF DE ÓPTICA GRÀCIA FV202601599`).
2. **Importe y fecha**: mismo importe y fecha valor entre 0 y 5 días después del apunte. Si hay empate, decide el parecido del nombre (aunque el banco lo recorte o le quite los acentos) y después la fecha más cercana.
3. **Varias facturas en un pago**: un cliente paga 2-5 facturas en una sola transferencia y el programa encuentra qué combinación suma exactamente ese importe.
4. **Cobros que llegan de menos**: mismo cliente y factura, pero el importe no coincide (comisiones que descuenta el cliente, abonos…).

Lo que queda se clasifica:

- **Solo en el banco**: comisiones, intereses, compras con tarjeta… Cada uno sale con su **asiento propuesto** (626, 769, 629…).
- **Solo en contabilidad**: pagos en tránsito que el banco todavía no ha cargado.

Y se hace el **cuadre de saldos**: saldo del banco ± partidas pendientes = saldo contable. Si no da 0,00 €, algo se ha escapado.

## El Excel

| Hoja | Qué tiene |
|---|---|
| Resumen | Cuadre de saldos al céntimo, cómo se ha conciliado y qué queda pendiente |
| Conciliados | Cada movimiento del banco con su apunte (o apuntes) y el método usado |
| Solo en el banco | Lo que falta contabilizar, con la cuenta propuesta |
| Solo en contabilidad | Pagos en tránsito |
| Asientos propuestos | Los asientos para dejarlo todo cuadrado, con debe = haber |

## Pruébalo

```bash
pip install -r requirements.txt
python generar_datos.py   # 2.000 movimientos de banco inventados + el mayor contable
python conciliar.py       # → salida/conciliacion.xlsx
pytest                    # comprueba que cada movimiento acaba donde debe y que cuadra al céntimo
```

Con tus archivos: `python conciliar.py --banco extracto.csv --mayor mayor.csv --saldo-inicial 48350.27`

## Los datos de prueba

Tres meses de una empresa inventada: cobros de 12 clientes y pagos a 8 proveedores, todos ficticios. El extracto viene como lo exporta un banco: fechas valor que no coinciden con la contabilidad, conceptos en mayúsculas, recortados y sin acentos, y la coma como separador decimal. Dentro hay remesas que pagan varias facturas a la vez, cobros que llegan con descuento, comisiones, intereses, compras con tarjeta sin contabilizar y pagos en tránsito a fin de mes.

Los tests comprueban que **los 2.000 movimientos acaban exactamente donde deben** y que ninguno se usa dos veces.

Hecho por [José Candon Rubio](https://josecrub.com) · Python, openpyxl.
