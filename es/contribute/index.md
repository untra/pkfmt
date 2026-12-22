---
lang: "es"
page_id: "contribute"
title: "Documenta un juego"
section: "contribute"
permalink: "/contribute/"
---
Un ROM hack puede aportar hasta tres elementos:

1. **Formato de archivo propio (opcional, máximo uno por ROM hack)** — Registra un archivo `layout-v2` en `registry/formats/` con `category: "custom"`, `romhack` y `format_version`, o reutiliza un formato oficial `.pkx` (`pk1`–`pk5`).
2. **Esquema de Pokédex del ROM hack** — Define especies, movimientos, objetos, habilidades, Balls y lugares mediante un perfil [profile-v3]({{ site.baseurl }}/schemas/profile-v3.json) o un paquete versionado `romhack-v2` (ver [el paquete de ejemplo]({{ site.baseurl }}/examples/romhack-pack/manifest.json)).
3. **Correspondencias** — Aporta transformaciones `format-mapping-v1` cuando cambie el formato binario y traducciones de Pokédex hacia **al menos un perfil oficial `.pkx`** (y opcionalmente otros ROM hacks).

Envía una solicitud de cambios con versión, variante, revisión de origen, licencia, pruebas sintéticas y ambos idiomas. No envíes ROM ni partidas personales.
