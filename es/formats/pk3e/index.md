---
lang: "es"
page_id: "formats/pk3e"
title: "PK3E · pokeemerald-expansion"
section: "formats/pk3e"
permalink: "/formats/pk3e/"
format: "pk3e"
---
Formato propio reempaquetado de 3.ª generación empleado por [rh-hideout/pokeemerald-expansion](https://github.com/rh-hideout/pokeemerald-expansion) y los ROM hacks basados en él, definido en [`include/pokemon.h`](https://github.com/rh-hideout/pokeemerald-expansion/blob/master/include/pokemon.h) y [`src/pokemon.c`](https://github.com/rh-hideout/pokeemerald-expansion/blob/master/src/pokemon.c).

`pk3e` conserva los tamaños de Esmeralda original (`BoxPokemon` de 80 bytes y `Pokemon` de 100 bytes), el cifrado XOR (`otId ^ personality`), la permutación de 24 órdenes (`personality % 24`) y la suma de control de 16 bits (`CalculateBoxMonChecksum`), mientras reempaqueta las cuatro subestructuras de 12 bytes y los bits libres de la cabecera para incluir datos de 4.ª–9.ª generación: especies y movimientos de 11 bits (hasta 2.047), objetos de 10 bits (hasta 1.023), Poké Balls de 6 bits (reubicadas en Substruct 0), motes de 12 caracteres (`nickname11`/`nickname12`), ranuras de habilidad de 2 bits (reubicadas en la palabra de cintas), rastreador de evolución de 10 bits, indicadores de Entrenamiento Extremo, Teratipo, nivel Dinamax, factor Gigamax, modificador de naturaleza oculta (mentas), estado comprimido en caja, PS perdidos y modificador variocolor.
