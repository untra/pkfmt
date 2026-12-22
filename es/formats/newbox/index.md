---
lang: "es"
page_id: "formats/newbox"
title: "Newbox · Polished Crystal"
section: "formats/newbox"
permalink: "/formats/newbox/"
format: "newbox"
---
Registro nativo de almacenamiento Pokémon de 9 bits (`savemon_struct` / `pokedb`, 49 bytes) definido por la [especificación `newbox` de Polished Crystal](https://github.com/Rangi42/polishedcrystal/blob/master/docs/newbox_format.md). Tanto las compilaciones estándar como faithful de Polished Crystal comparten esta única estructura binaria; los cambios de Pokédex por versión se registran en los perfiles `3.1.x` y `3.2.x`, y los ajustes propios de la variante faithful se conservan aparte como deltas compactos.

En un archivo `.sav`, 16 cajas guardadas de 33 bytes (`0x2F20–0x3130`) guardan punteros indirectos de 1 a 167 e indicadores de banco hacia dos bancos `pokedb` en SRAM (`0x4000–0x5FF7` y `0x6000–0x7FF7`, 167 entradas cada uno, 334 en total). Los bytes `0x00–0x15` coinciden con `party_struct`, codificando especies de 9 bits (`byte 0x00` + bit 5 de `byte 0x15`) y formas de 5 bits. Los bytes `0x20–0x30` guardan el mote y EO en GSC de 7 bits modificado mientras sus bits altos transportan la suma de control de 16 bits (semilla `127`; el bit alto de `0x30` debe ser `0`).
