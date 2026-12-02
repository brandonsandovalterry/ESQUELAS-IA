# Partidas de la anotación de inscripción

Actualización aditiva del 02/12/2026: `/api/extract/inscrito` conserva todos sus
campos y añade `data.partidasInscritas`, lista nullable de strings únicos con
todas las partidas del bloque de actos inscritos. No son números de asiento,
antecedentes ni referencias del cuerpo. `numeroPartida` conserva su contrato.

La extracción obtiene partidas, fecha impresa, fecha de presentación e importes
en la misma llamada a IA. No reemplaza la fecha impresa por la del seguimiento
oficial ni decide la publicación de un resultado. Perú Notarial comprueba
historial único, identidad, partidas oficiales y asientos antes de vincular el
documento. Una lista ausente o no verificable permanece null.

Regresiones offline: `python -m unittest discover -s tests -v`. Incluyen los
campos legacy, montos pagados/cobrados/devolución, todas las partidas de un acto
múltiple, fechas distintas y una sola llamada simulada de IA.
