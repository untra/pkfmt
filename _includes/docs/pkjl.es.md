## Intercambio entre cartuchos de la edición Original

[Johto Legends de aforward9600](https://github.com/aforward9600/JohtoLegends/tree/2eaecf670af24ccf1deca7f8ecfc39cca86257ec) usa la expansión pokecrystal16 de aaaaaa123456789. Cada cartucho puede asignar un ID temporal distinto a Sudowoodo. Las [rutinas de intercambio](https://github.com/aforward9600/JohtoLegends/blob/2eaecf670af24ccf1deca7f8ecfc39cca86257ec/engine/link/link.asm) envían cinco índices en little endian por posición del equipo. El receptor asigna sus propios ID.

PKJL es la convención de pkfmt para una posición decodificada de 81 bytes. Toma la marca de especie, el registro de 48 bytes, el nombre del EO y el mote de 11 bytes cada uno de la misma posición del equipo de seis. Añade los diez bytes de índices correspondientes. Comprueba la suma de control antes de restaurar los bytes escapados. Conserva la marca de huevo por separado. El registro de caja carece de este contexto.

Los bytes `00 01 01 01` en `0x47` identifican a Sudowoodo (256) y Canto Helado (257). En HGSS corresponden a 185 y 420. Cristal admite a Sudowoodo, pero el movimiento impide la conversión.

## Formas exactas

Usa la Pokédex Original para ambas rutas. Conserva la letra de Unown mediante los VD en Cristal y el campo de forma en HGSS. Rechaza formas regionales incompatibles, huevos y especies sin equivalente exacto. La evaluación del catálogo por sí sola no garantiza la legalidad.
