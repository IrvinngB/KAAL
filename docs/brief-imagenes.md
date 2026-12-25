# KAAL — Brief de imágenes

Identidad: **expedición técnica**. Fotografía de alta montaña real, documental: fría, oscura, sin fantasía. El naranja `#FF6B2C` es de la interfaz (acciones, el logo), así que **las imágenes no llevan naranja**: azules, negros, grises y blanco de nieve.

Todas van en `mors-frontend/public/images/` con el nombre indicado. El código ya las busca ahí; mientras falten, la pantalla muestra el fondo liso.

## Reglas para todas

- **Formato:** JPG o WebP, calidad 75–80, **≤ 400 KB** cada una (se cargan al abrir el juego).
- **Tono:** baja exposición, contraste suave, saturación baja. Encima van textos en `#EAF0F4`: la zona donde va texto tiene que ser oscura y sin detalle.
- **Sin personas reconocibles, sin logos ni marcas** (ropa, carpas, banderas de patrocinio).
- **Licencia:** si son fotos reales, solo licencias que permitan uso comercial (Unsplash, Pexels, Wikimedia con CC BY / CC BY-SA). Anotá autor, enlace y licencia de cada una en `mors-frontend/public/images/CREDITOS.md`. Si son generadas, guardá el prompt usado en ese mismo archivo.

---

## 1. Respaldo sin WebGL: resuelto

`k2-respaldo.jpg` es una captura de la propia escena 3D. La usan el menú y la partida si el navegador no tiene WebGL. No hace falta buscar foto.

## 2 y 3. Cima y muerte: resueltas

Usan la escena 3D: la cima, el K2 entero al amanecer con la ruta completa; la muerte, el punto exacto donde quedaste y lo que faltaba. Dicen más de la partida que una foto fija, así que `summit.jpg` y `gameover.jpg` ya no hacen falta.

## 4. Retratos de rol (prioridad media, opcional)

Cinco archivos cuadrados de 800 × 800: `rol-sherpa.jpg`, `rol-clasico.jpg`, `rol-investigador.jpg`, `rol-tecnico.jpg`, `rol-medico.jpg`.

- **Estilo común (clave):** misma luz, mismo fondo oscuro liso y mismo encuadre de busto. Rostros **ocultos** por capucha y gafas de glaciar, en la línea del logo de la capucha: nunca una cara reconocible.
- **Qué distingue a cada uno**, un objeto en primer plano:

| Rol | Objeto | Detalle |
|---|---|---|
| Sherpa | cuerdas al hombro | ropa más gastada, gorro tradicional bajo la capucha |
| Alpinista Clásico | piolet clásico de madera | equipo sobrio, sin tecnología |
| Investigador | anemómetro o libreta con datos | sensores al cuello |
| Escalador Técnico | crampones y mosquetones | arnés visible |
| Médico | botiquín rojo con cruz | estetoscopio bajo la chaqueta |

> Prompt base: *portrait of a high-altitude mountaineer, face completely hidden by a fur-lined hood and reflective glacier goggles, holding [OBJETO], dark plain background, cold rim light from the left, documentary style, muted colors, square 1:1*

## 5. Tarjeta para compartir `og-kaal.jpg` (lo hago yo)

1200 × 630 para enlaces en WhatsApp o redes. La compongo con el logo y una captura del K2 en 3D; no hace falta conseguir nada.

---

## Qué falta

Solo los retratos de rol, y son opcionales: hoy cada rol se distingue con su icono.
