# K2 en 3D

El menú y la partida muestran el K2 con **relieve real**. En la partida es el tablero: sigue tu altitud, el clima y la hora.

## Cómo se arma

1. **Relieve:** Copernicus a 31,25 m, su resolución nativa (513 × 513 sobre 16 × 16 km).
2. **Detalle (`terrainBake.ts`):** al cargar, la GPU genera una sola vez lo que el satélite no ve: canaletas que bajan por la pendiente, normales, oclusión ambiental y sombras proyectadas del sol y de la luna. No se descargan texturas. **Ese detalle fino es inventado**, no medido.
3. **Superficie (`shaders.ts`):** roca donde es empinado, nieve en lo tendido y en las canaletas, bruma, niebla de valle, nubes y estrellas.
4. **Atmósfera (`atmosphere.ts`):** cinco climas × día o noche, con transición suave entre turnos.

Encima van las cotas del juego (**7000 m en ámbar**, **8000 m en rojo**) y la **ruta Abruzzi**: naranja lo recorrido, punteado lo que falta.

## Archivos

| Archivo | Qué es |
| --- | --- |
| `mors-frontend/public/terrain/k2.bin` | Alturas, `uint16` little-endian, decímetros sobre 4000 m. Fila 0 = norte, columna 0 = oeste. 514 KB. |
| `mors-frontend/src/assets/k2-terrain.json` | Metadatos, campos (fila, columna, altitud nominal), travesía y fuente. |
| `mors-frontend/src/three/terrainData.ts` | Carga de alturas y ruta. |
| `mors-frontend/src/three/k2Scene.ts` | Escena, cámara, etiquetas y bucle. |
| `mors-frontend/src/components/terrain/K2Mountain.vue` | El componente. Carga three.js en un chunk aparte (≈136 KB gzip) al montarse. |

## Comportamiento

- **Cámara:** encuadra al escalador y la cima en el espacio que deja el HUD (`insets`).
- **Calidad:** en pantallas táctiles usa texturas de 1024 (2048 en escritorio), menos geometría y unos 30 cuadros por segundo. Si el equipo no llega, baja la resolución sola.
- **Sin WebGL2** o si falla la carga, se muestra el slot `fallback` (`k2-respaldo.jpg`).
- **`prefers-reduced-motion`:** cámara fija y sin nieve en movimiento; se redibuja solo cuando algo cambia.
- Fuera de pantalla o con la pestaña oculta, el bucle se pausa.
- En la partida podés **arrastrar** para girar la montaña.

## Fuente de los datos

Copernicus DEM GLO-30 (DSM, tile N35E076, release 2021), remuestreado.
© DLR e.V. 2010-2014 y © Airbus Defence and Space GmbH 2014-2018, provisto bajo COPERNICUS por la Unión Europea y la ESA; todos los derechos reservados.
La licencia de Copernicus DEM permite el uso y la redistribución gratuitos, también comerciales, si se cita la fuente. El crédito aparece al pie del menú.

Los datos de partida (641 × 641, 31,25 m) y las posiciones aproximadas de los campos vienen de un proyecto open source de un K2 en three.js (`ruisbasement-code/k2`). Las altitudes de los campos coinciden con las del Abruzzi: C1 6062, C2 6699, C3 7197, C4 7598, cuello de botella 8206. La cima del modelo queda en unos 8571 m, porque el DSM la suaviza; cuando el juego marca 8611 m, el punto se pone en la cima.
