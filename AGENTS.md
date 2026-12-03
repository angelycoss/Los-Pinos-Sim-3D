# AGENTS.md — guía para personas e IA que editen este proyecto

## Objetivo
Villanueva Warfare 3D (nombre del juego desde la 0.0.3; el repositorio y el paquete conservan el nombre original) — juego 3D de Android (OpenGL ES 2.0, Kotlin, sin dependencias externas) que muestra el mapa de la zona de bloques de apartamentos de Holguín (Cuba) (extracto OSM `data/holguin.gpkg`; el mapa anterior de Los Pinos sigue en `data/lp.gpkg`) en blanco/gris claro, sin texturas: suelo, áreas, calles y edificios extruidos. El jugador camina en primera persona. Proyecto personal de aprendizaje, no se comparte.
El usuario trabaja SOLO desde un teléfono: nada de PC; todo se compila en GitHub Actions. No tiene conocimientos de programación: los pasos manuales se explican con nombres exactos de botones.

## Estructura
- `app/build.gradle.kts` — versión (`gameVersion`), paquete, firma.
- `app/src/main/java/com/claude/lospinossim3d/` — `MainActivity` (ventana), `GameRenderer` (OpenGL), `World` (carga malla y colisiones), `Player` (estado y movimiento), `ControlsView` (joystick/mirar/correr).
- `app/src/main/assets/map.bin`, `footprints.json` y `meta.json` (punto de inicio) — GENERADOS por `tools/build_map.py` desde `data/holguin.gpkg`.
- `tools/build_map.py` — convierte el mapa en malla 3D (`python3 tools/build_map.py data/holguin.gpkg`; Python 3 + numpy). Solo hay que repetirlo si cambia el mapa o su aspecto.
- `.github/workflows/build.yml` — compilación, firma y publicación en Releases.
- `app/debug.keystore` — clave de firma fija (ver Firma).

## Cómo compilar
Se compila solo al subir a la rama `main` (o *Actions › Build APK › Run workflow*). El APK firmado queda en *Releases* como `VillanuevaWarfare3D-<versión>.apk`; enlace: `https://github.com/angelycoss/Los-Pinos-Sim-3D/releases/download/v<versión>/VillanuevaWarfare3D-<versión>.apk`.
No hay compilador local: tras cada subida hay que revisar el resultado (`gh run list`, `gh run view <id> --log-failed`) y corregir errores.

## Versionado
Primera versión 0.0.1; cada edición publicada sube el último número (0.0.2, 0.0.3…). Se cambia solo `gameVersion` en `app/build.gradle.kts`; el `versionCode` se calcula (mayor*10000+menor*100+parche) y siempre sube.

## Paquete
`com.claude.lospinossim3d`. NO CAMBIAR NUNCA (cambiarlo impide actualizar encima).

## Firma
Firma SENCILLA, decidida por el usuario (proyecto personal que no se comparte): todas las versiones se firman con la clave fija `app/debug.keystore` (contraseña `android`, alias `androiddebugkey`), que está en el repositorio. Así cada versión se instala encima de la anterior sin perder datos. Reglas: NO reemplazar ni regenerar `app/debug.keystore` (si cambia, no se podrá actualizar encima y habría que desinstalar). Esta clave es pública: cualquiera podría firmar una app que se instale como actualización de esta; no vale para publicar la app.

## Límite de archivos
Ningún archivo del repositorio puede pasar de 24 MB (el workflow lo comprueba y falla si ocurre). Reutilizar recursos; comprimir o dividir lo grande. Tamaños actuales: `map.bin` ≈ 2,5 MB, `data/lp.gpkg` ≈ 0,8 MB.

## Reglas que no deben romperse
- No cambiar el paquete ni `app/debug.keystore`. No quitar el límite de 24 MB.
- Subir la versión en cada publicación y actualizar este archivo.
- Ejes: x este, y arriba, z sur (norte = -z). Origen = centro del mapa (lo calcula `build_map.py`).
- No decir que algo funciona sin verlo compilar; nunca se ha probado en un dispositivo salvo que el historial lo diga.
- Sin dependencias externas: APK pequeño.
- El mapa NO trae altura del terreno: el suelo es plano (`Player.groundAt`). Si se consigue un modelo de elevación, hay que añadirlo en `build_map.py` y en `groundAt`.

## Estado actual (0.0.9)
Edificio especial en 20.87880, -76.24396 (`SPECIAL_LL`, función `special_building` de `build_map.py`): color crema y forma de la foto del usuario (cara sur con 4 balcones centrales, escalera al este sobre el techo con alero, aleros, persianas blancas, plinto gris, alerones escalonados en la cara oeste; foto tomada desde la casa de 20.87849, -76.24400). Casa especial en 20.87854, -76.24390 (`HOUSE_LL`, función `special_house`): 2 plantas (frente al norte), planta baja naranja, planta alta crema, franjas grises, persianas, porche con columna, balcones con baranda oscura, celosía, techo oscuro y 3 tinacos (foto tomada desde el edificio de 20.87883, -76.24419). El FRENTE es la cara norte (20.87857, -76.24391: ventana, balcón grande con porche, columna, balcón estrecho); el COSTADO es la cara oeste (20.87851, -76.24394: zócalo gris, entrada a la escalera, muro calado, tinacos en el techo). Segunda casa especial en 20.87852, -76.24401 (`HOUSE2_LL`, función `special_house2`, foto tomada desde el 3.er piso del edificio de 20.87878, -76.24416): frente = cara norte (20.87856, -76.24402): planta baja menta con base ocre, dos rejas blancas con columna central, losa de concreto con balaustrada, planta alta blanca con dos balcones enrejados y ventana de persianas; costado oeste con celosías; techo de concreto con tanque azul sobre bloques. Tercera casa especial en 20.87854, -76.24422 (`HOUSE3_LL`, función `special_house3`, foto tomada desde 20.87876, -76.24412 mirando al sur): frente = cara norte; de oeste a este: ala crema con ventana de persianas y ventana de hierro forjado, pilar de ladrillo gris-azul, portal con reja negra y toldo, balcón con balaustres de marfil sobre pared amarilla de ladrillo con reja y aire acondicionado, pilastra amarilla, franja gris manchada entre plantas. La cara oeste y la sur no tienen foto (lisas). No se modeló el carro rojo ni el poste de la foto. Son los únicos edificios con color; el resto es blanco. Vértice = 10 floats (x y z nx ny nz sombra r g b), stride 40 bytes en `World.kt`/`GameRenderer.kt`. Aparece en lat 20.87863, lon -76.24403 (`START_LL` en `tools/build_map.py`). Mapa en 3D de Holguín (168 edificios; 39 de 5 plantas con cornisas, balcones y caja de escalera, según la foto de referencia del usuario: bloques de hormigón de 5 pisos), niebla clara, caminar/correr, mirar, colisión con edificios. Todo blanco/gris claro, sin texturas. Alturas: 2,9 m por planta usando `building:levels` de OSM (2 plantas si no hay dato, 1 si es casa).

- AK (`Gun.kt`): arma en primera persona, modelo blanco/gris sin texturas, disparo automático (~10/s) con munición infinita, botón FUEGO abajo a la derecha (mantener pulsado), fogonazo, estelas, nubes de impacto y sonido `sfx/shot.wav` (generado por `tools/make_sfx.py`). El disparo es instantáneo (rayo): choca con el suelo y los edificios (altura = último número de cada entrada de `footprints.json`). Aún no hay enemigos ni daño.

## Errores conocidos / límites
- No hay árboles ni otros objetos: el mapa de OSM no trae árboles. Las imágenes de satélite que dio el usuario muestran árboles entre los bloques, tejados rojizos y una gran explanada de tierra/grava en el centro (pistas visuales para futuras versiones).
- Sin probar en dispositivo (solo compila en CI).
- Edificios sin patios interiores (solo el contorno exterior); alturas estimadas (3 m por piso).
- Las áreas se apilan por tamaño en 3 capas (puede haber parpadeo si se solapan en la misma capa).
- Sin relieve, sin cielo/sol dinámico, sin sonido.

## Historial de cambios
- 0.0.1 — Primera versión: mapa 3D blanco de Los Pinos, caminar con joystick, colisión con edificios, firma sencilla con clave fija del repositorio y publicación automática en Releases.
- 0.0.2 — Mapa nuevo (Holguín, bloques de apartamentos) en lugar de Los Pinos; edificios de 5 plantas con cornisas, balcones y caja de escalera; punto de inicio en una calle (`meta.json`).
- 0.0.3 — Nombre del juego: Villanueva Warfare 3D (etiqueta de la app, texto en pantalla, APK `VillanuevaWarfare3D-<versión>.apk`). Aparición en 20.87863, -76.24403.
- 0.0.4 — Edificio de 20.87880, -76.24396 con color crema y la forma de la foto; los vértices ahora llevan color.
- 0.0.5 — Casa de 20.87854, -76.24390 con la forma y los colores de la foto (porche, balcones, tinacos).
- 0.0.6 — Corregido el frente de la casa de 20.87854, -76.24390: el frente es la cara norte y el costado la oeste (antes estaban al revés).
- 0.0.7 — Segunda casa especial (20.87852, -76.24401) con rejas blancas, balaustrada y tanque azul.
- 0.0.8 — AK en primera persona con disparo automático infinito (botón FUEGO), sonido, fogonazo, estelas e impactos; el rayo choca con edificios y suelo.
- 0.0.9 — Tercera casa especial (20.87854, -76.24422): balcón de balaustres, pared amarilla, portal enrejado.
