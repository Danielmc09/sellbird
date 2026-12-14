# SPEC 15 — «Enviar mensaje» como ventana enfocada

Estado: implementada. Origen: Angel vio el asistente de tres pasos apilado arriba de la ficha, con el resto de la ficha mezclado debajo.

## Intención

Mientras el asistente está abierto es lo único en pantalla: una ventana sobre la ficha, con pasos claros, un solo botón principal por paso y siempre Atrás y Cerrar a la vista.

## Qué cambia (solo presentación; el flujo y las rutas no cambian)

1. El asistente vive en `<dialog id="send-dialog">` (modal nativo: fondo atenuado, foco atrapado, Esc cierra). La ficha ya no lo lleva dentro.
2. Cabecera fija con «Enviar mensaje», el nombre y «Cerrar ✕» siempre visible; «Paso N de 3» más los tres pasos.
3. Pie fijo: «← Atrás» a la izquierda y el botón principal a la derecha (Continuar / Aprobar y enviar / Abrir mi correo / Abrir WhatsApp). En el paso 2 la acción es elegir una tarjeta.
4. Títulos grandes en forma de pregunta: «¿A quién le escribes?», «¿Por dónde le escribes?».
5. Estados vacíos con salida: sin teléfono → «Sin número no hay WhatsApp» y «Buscarlo con Enriquecer» (lleva a Encontrar); correo sin verificar → «Sellbird no lo envía solo, pero tú sí puedes escribirle»; un canal bloqueado muestra el motivo y la acción para arreglarlo, no un botón gris mudo.
6. Móvil: el pie se apila y los pasos no activos se reducen al número.

## Restricciones

Nada de envío nuevo: aprobar sigue siendo un clic; el primer WhatsApp lo envía la persona. Se conserva todo lo de Sellbird; mismo estilo «Ajustes del Sistema».

## Pruebas

`test_guided_navigation::test_send_message_is_a_focused_dialog` y `test_send_message_dialog_in_the_real_panel` (abre el panel real, comprueba modal, pasos, Atrás, Cerrar, Esc y los estados vacíos). Capturas en `design/enviar-mensaje/`.
