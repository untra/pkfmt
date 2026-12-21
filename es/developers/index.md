---
lang: "es"
page_id: "developers"
title: "Descargas del registro"
section: "developers"
permalink: "/developers/"
---
Fija la versión preliminar por SHA-256. Extrae el ZIP sin conexión. Resuelve las rutas desde la carpeta de cada manifiesto. Nunca deduzcas una ruta inversa ni identifiques el formato solo por la extensión.

## Publicar un perfil de juego

1. **Conservar el formato y cambiar la Pokédex.** Copia [Example Leaf]({{ site.baseurl }}/registry/profiles/example-leaf.json). Conserva pk3 y fija el resumen del perfil base del [índice]({{ site.baseurl }}/registry/index.json). Sustituye entradas completas por clave. Los números son locales.
2. **Definir un formato propio.** Incluye la estructura o usa un identificador existente. En [Polished Crystal]({{ site.baseurl }}/registry/formats/pc.json), el byte 0 y el bit 5 del byte 21 del equipo codifican a Bonsly con el número 259. La forma 1 corresponde al número nacional 438, forma 0. Cada segmento indica byte, bit inicial, ancho y bit de destino.
3. **Traducir entre juegos modificados.** Consulta [Example River]({{ site.baseurl }}/registry/profiles/example-river.json). Bulbasaur pasa del número 4 al 7. Declara cada dirección y fija el resumen de la base de destino. Las reglas explícitas preceden a las identidades compartidas únicas. Sin coincidencia se rechaza la traducción.

Ejecuta `python -m tools.build` y `python -m tools.pkfmt assess example-leaf example-river fixtures/leaf.json`. Publica el perfil completo de registry/generated por HTTPS o aporta el perfil fuente. La evaluación solo cubre los valores indicados. La utilidad lee y escribe el archivo binario.
