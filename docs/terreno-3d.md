# K2 en 3D

El menú y el panel de altitud de la partida muestran el K2 con **relieve real**, en estilo de mapa topográfico.

## Qué se ve

- Curvas de nivel cada 100 m y maestras cada 500 m, sobre un sombreado con luz desde el oeste-suroeste.
- **7000 m en ámbar**, donde la hipoxia empieza a quitar HP. **8000 m en rojo**, la zona de la muerte.
- La **ruta Abruzzi**: punteada por delante y naranja en el tramo ya recorrido. Pasa por el campo base, la base avanzada, C1 a C4, el cuello de botella y la cima.
- El **escalador** es un punto naranja que late. Se ubica en la ruta según `game.altitude`: si descendés, baja.

## Archivos

| Archivo | Qué es |
| --- | --- |
| `mors-frontend/public/terrain/k2.bin` | Alturas en metros, `uint16` little-endian, 257 × 257 sobre 12 × 12 km (unos 47 m por celda). Fila 0 = norte, columna 0 = oeste. Pesa 132 KB (95 KB con gzip). |
| `mors-frontend/src/assets/k2-terrain.json` | Metadatos, campos (fila, columna, altitud nominal), puntos de la travesía y fuente. |
| `mors-frontend/src/three/k2Scene.ts` | La escena three.js: malla, shader topográfico, ruta, etiquetas y cámara. |
| `mors-frontend/src/components/terrain/K2Mountain.vue` | El componente. Carga three.js en un chunk aparte (≈124 KB gzip) recién al montarse. |

## Comportamiento

- **Sin WebGL2** o si `k2.bin` no carga, se muestra el slot `fallback`: la foto del menú o la barra de altitud clásica.
- **`prefers-reduced-motion`**: la cámara queda fija y la escena solo se redibuja cuando cambia la altitud.
- Fuera de pantalla o con la pestaña oculta, el bucle se pausa.
- En la partida podés **arrastrar** para girar la montaña.
- En móvil el menú oculta las etiquetas de campos para que no choquen con el texto.

## Fuente de los datos

Copernicus DEM GLO-30 (DSM, tile N35E076, release 2021), remuestreado.
© DLR e.V. 2010-2014 y © Airbus Defence and Space GmbH 2014-2018, provisto bajo COPERNICUS por la Unión Europea y la ESA; todos los derechos reservados.
La licencia de Copernicus DEM permite el uso y la redistribución gratuitos, también comerciales, si se cita la fuente. El crédito aparece al pie del menú.

El recorte de partida (641 × 641, 31,25 m) y las posiciones aproximadas de los campos vienen de un proyecto open source de un K2 en three.js (`ruisbasement-code/k2`). Las altitudes de los campos coinciden con las del Abruzzi: C1 6062, C2 6699, C3 7197, C4 7598, cuello de botella 8206. La cima del modelo queda en unos 8571 m, porque el DSM la suaviza; cuando el juego marca 8611 m, el punto se pone en la cima.
