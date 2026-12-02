# Devolución explícita de tacha — 02/12/2026

`POST /api/extract/tachado` conserva el campo numérico histórico
`data.derechosPorDevolver` y añade `data.derechosPorDevolverConfirmado`.
El booleano se deriva de que la respuesta de la única lectura IA contenga un
importe válido, incluido cero. Si el importe falta o es inválido, conserva el
valor numérico histórico `0.0` con señal falsa. Los consumidores que requieren
certeza no deben tratar ese cero como un monto confirmado.

No hay OCR ni una segunda lectura IA para determinar presencia. La respuesta
solicitada al modelo mantiene `null` cuando el importe no está visible.
Pruebas aisladas: `python -m unittest discover -s tests -p 'test_*controller.py'`.
