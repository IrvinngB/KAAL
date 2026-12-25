# Pantalla de partida

**La montaña es el tablero.** El K2 en 3D ocupa toda la pantalla y la partida se lee como un duelo: arriba el rival, abajo vos.

| Zona | Qué muestra |
| --- | --- |
| Arriba | Zona, turno, clima, metros que faltan (la "vida" del K2, con marcas en 7000 y 8000 m) y lo que prepara la montaña (`forecast_window`). |
| Centro | Tu posición, la ruta y adónde te llevaría la acción elegida. |
| Abajo | Vitales, válvula de O₂ y acciones. |

## Reglas

- **Vista previa:** al pasar por una acción, el contorno en las barras muestra cuánto cambian y el círculo en la ruta adónde llegás. Todo sale de `previews`; el frontend no calcula reglas.
- **Las existencias van en la acción que las gasta:** Comer muestra las raciones, Asegurar las cuerdas.
- **Confirmar solo lo que puede matarte:** avance agresivo con 10 % o más de caída, cualquier acción cuyo costo te deje sin HP y acampar sin gas en tormenta. Asegurar ruta ya no pide confirmación.
- **La hipoxia tiene su aviso.** En las acciones chicas no se repite; ahí solo figuran los HP que cuesta la acción en sí, desde 2.
- **Volver al menú no borra la partida:** Continuar la retoma.
- **Voluntad:** en duda y desesperación cambian los textos; en desesperación la montaña pierde color y los botones tiemblan.

## Tamaños

Desde 1280 px, disposición de escritorio. Por debajo, la de móvil. Probado en 360 × 740, 390 × 844, 1024 × 768, 1280 × 720, 1366 × 768, 1440 × 900 y 1920 × 1080.

# Roles, muerte y cima

Las tres comparten `ExpeditionLayout`: el panel a un lado y el K2 al otro (arriba en móvil).

- **Roles:** ordenados de fácil a difícil. La marca blanca de cada barra es 100, el máximo sin rol; la barra va de 80 a 120.
- **Muerte:** la montaña con el clima y la hora en que moriste. "Volver a intentarlo" mantiene el rol.
- **Cima:** siempre al amanecer, sin importar el clima.
- **El motor puede pasar de 8611 m** si caés en el último paso. La pantalla y el epitafio lo recortan a la altura del K2; la regla del motor no cambia.
- **Recargar** en la partida, la muerte o la cima retoma la sesión guardada. El epitafio no se guarda: al recargar se muestra la última narrativa.

# Guía de supervivencia

La guía es un ascenso: cada capítulo ocurre a una altitud y el K2 acompaña con el punto en la ruta, el clima y la hora. En móvil la montaña queda fija arriba.

Los números salen de `GET /game/rules` (`balance.toml`). El texto explica la regla y nunca copia el valor.
