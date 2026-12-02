# Emisión y plazo de subsanación de observados

Cambio aditivo del 02/12/2026. En `/api/extract/observado`, `fechaObservacion`
conserva su significado histórico: el plazo impreso para subsanar y pagar mayor
derecho. No es la fecha de emisión de la esquela y no debe compararse con la
fecha del movimiento registral.

Se agrega `data.fechaEmision`, nullable, con la fecha de emisión explícita del
documento, normalizada como `dd/MM/yyyy`. Si no es visible queda `null`: no se
toma de la presentación, vencimiento ni plazo de subsanación. Se extrae junto
con los campos anteriores en la misma llamada de IA. No cambia parámetros ni
campos obligatorios y los consumidores anteriores mantienen su contrato.

Perú Notarial usa esta emisión para vincular un observado con el día del hito
oficial y sigue guardando `fechaObservacion` como plazo de subsanación. Una
fecha impresa contradictoria permanece pendiente. Si la API informa
`fechaEmision:null`, el consumidor puede vincularla exclusivamente cuando el
historial oficial completo y no truncado contiene una sola observación y la
descarga devuelve un único PDF de ese título. Perú Notarial firma ese vínculo
oficial sin inventar fecha impresa. Varias observaciones, varios candidatos o
una identidad contradictoria impiden usar esa correspondencia. Las
extracciones antiguas sin ese campo se actualizan una sola vez cuando se requiere
esa prueba; las posteriores verificaciones reutilizan la extracción firmada.

El commit previo de esta rama conserva la normalización de año/número de título
y formatos que ya estaba modificada en producción. No incluye cambios ajenos de
`.gitignore`, `README.md` ni `.python-version`. Respaldar y conservar esas
diferencias al actualizar el servidor desde Git.

Pruebas sin red: `python -m unittest discover -s tests -v`. El cliente de IA está
simulado: comprueban una sola llamada, emisión distinta de subsanación, fecha
ausente/imposible, normalización de título y compatibilidad de importes.
