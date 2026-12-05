# KAAL — Brief de imágenes

Identidad: **expedición técnica**. Fotografía de alta montaña real, documental: fría, oscura, sin fantasía. El naranja `#FF6B2C` es de la interfaz (acciones, el logo), así que **las imágenes no llevan naranja**: azules, negros, grises y blanco de nieve.

Todas van en `mors-frontend/public/images/` con el nombre indicado. El código ya las busca ahí; mientras falten, la pantalla muestra el fondo liso.

## Reglas para todas

- **Formato:** JPG o WebP, calidad 75–80, **≤ 400 KB** cada una (se cargan al abrir el juego).
- **Tono:** baja exposición, contraste suave, saturación baja. Encima van textos en `#EAF0F4`: la zona donde va texto tiene que ser oscura y sin detalle.
- **Sin personas reconocibles, sin logos ni marcas** (ropa, carpas, banderas de patrocinio).
- **Licencia:** si son fotos reales, solo licencias que permitan uso comercial (Unsplash, Pexels, Wikimedia con CC BY / CC BY-SA). Anotá autor, enlace y licencia de cada una en `mors-frontend/public/images/CREDITOS.md`. Si son generadas, guardá el prompt usado en ese mismo archivo.

---

## 1. `menu-k2.jpg` — respaldo del menú (prioridad baja)

> El menú ahora usa el **K2 en 3D con relieve real** (ver `docs/terreno-3d.md`). Esta foto solo aparece si el navegador no tiene WebGL. Conseguila al final, o nunca.


- **Tamaño:** 2560 × 1440.
- **Qué:** el K2 entero, reconocible por su pirámide, a la hora azul o justo antes del amanecer. Vista desde el sureste (glaciar Baltoro / Concordia), la clásica.
- **Encuadre:** la montaña en el **tercio derecho**. La mitad izquierda tiene que ser cielo o sombra casi negra, porque ahí van el logo, el título y los botones.
- **Ambiente:** silencio y escala. Cielo azul profundo o con estrellas tenues; nieve con luz fría.

**Versión móvil `menu-k2-mobile.jpg`** (1080 × 1920): la misma montaña, centrada y en la **mitad inferior**; la mitad superior oscura para el texto.

> Prompt sugerido (si se genera): *K2 mountain at blue hour before dawn, seen from Concordia on the Baltoro glacier, documentary expedition photography, pyramid summit on the right third, left half deep dark sky with faint stars, cold blue and black tones, low exposure, no people, no orange, ultra wide, 16:9*

## 2. `summit.jpg` — pantalla de cima (prioridad alta)

- **Tamaño:** 2560 × 1440.
- **Qué:** la arista final o la vista desde la cima: mar de nubes debajo, otras cumbres del Karakórum asomando, primera luz en el horizonte. Es la recompensa: la única imagen con algo de calidez (dorado pálido en el horizonte, nunca naranja saturado).
- **Encuadre:** horizonte en el tercio inferior. Arriba, cielo limpio para el texto "8611 m".

> Prompt sugerido: *view from the summit of K2 at first light, sea of clouds below, distant Karakoram peaks, thin pale gold line on the horizon, vast clean dark blue sky in the upper two thirds, documentary high-altitude photography, no people, no flags, 16:9*

## 3. `gameover.jpg` — pantalla de muerte (prioridad alta)

- **Tamaño:** 2560 × 1440.
- **Qué:** ventisca en altura: visibilidad casi nula, un piolet clavado en la nieve o huellas que el viento ya está borrando. Nada explícito ni cuerpos.
- **Encuadre:** el objeto pequeño, abajo y a un lado. El resto, blanco grisáceo y oscuro, donde va el epitafio.

> Prompt sugerido: *whiteout blizzard high on a mountain, an ice axe stuck in the snow small in the lower left, footprints being erased by wind, almost no visibility, desaturated grey and dark blue, quiet and somber, documentary photography, no people, 16:9*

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

## Orden recomendado

1. `summit.jpg` y `gameover.jpg`: cierran la partida.
2. Retratos de rol, si querés darle más personalidad a la selección.
3. `menu-k2.jpg` (+ móvil): solo respaldo sin WebGL.
