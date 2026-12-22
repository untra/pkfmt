---
lang: "es"
page_id: "developers"
title: "Descargas del registro"
section: "developers"
permalink: "/developers/"
---
Fija la versión preliminar por SHA-256. Extrae el ZIP sin conexión. Resuelve las rutas desde la carpeta de cada manifiesto. Nunca deduzcas una ruta inversa ni identifiques el formato solo por la extensión.

## Publicar un ROM hack (hasta tres elementos)

1. **Formato de archivo propio (opcional, máximo uno por ROM hack).** Reutiliza un formato oficial `.pkx` (`pk1`–`pk5`) o publica una única estructura versionada `layout-v2` en `registry/formats/` con `"$schema": "../../schemas/layout-v2.json"`, `category: "custom"`, `romhack` y `format_version`. En [Polished Crystal (`pkpc`)]({{ site.baseurl }}/registry/formats/pkpc.json), el byte 20 y el bit 5 del byte 41 codifican a Bonsly con el número 259, y la forma 1 corresponde al número nacional 438, forma 0. Cada segmento indica `[byte, bit_inicial, ancho, bit_destino]`.
2. **Esquema de Pokédex del ROM hack.** Crea un archivo [profile-v3]({{ site.baseurl }}/schemas/profile-v3.json) (`kind: "romhack"`) o un paquete `romhack-v2` (ver [el paquete de ejemplo]({{ site.baseurl }}/examples/romhack-pack/manifest.json)). Opcionalmente fija un perfil base del [índice]({{ site.baseurl }}/registry/index.json) y sustituye entradas completas por clave. Los números son locales.
3. **Correspondencias de formato y Pokédex.** Si se cruzan formatos binarios distintos, añade una especificación validada [format-mapping-v1]({{ site.baseurl }}/schemas/format-mapping-v1.json) (como [`pkpc--pk4`]({{ site.baseurl }}/registry/format-mappings/pkpc--pk4.json)). Todo perfil de ROM hack debe declarar traducciones hacia **al menos un perfil oficial `.pkx`**, y también puede declarar rutas hacia otros ROM hacks o variantes. Fija el resumen de cada base destino; las reglas explícitas preceden a las identidades compartidas únicas; sin coincidencia se rechaza.

Ejecuta `python -m tools.build` y `python -m tools.pkfmt assess polished-crystal-3.2.1-nonfaithful pk5-b2w2 fixtures/bonsly.json`. Publica el perfil completo de `registry/generated` por HTTPS o aporta el perfil fuente. La evaluación solo cubre los valores indicados. La utilidad lee y escribe el archivo binario.
