# AGENTS.md — guía para personas e IA que editen este proyecto

## Objetivo
Juego 3D de Android (OpenGL ES 2.0, Kotlin, sin dependencias externas) que muestra el mapa de Los Pinos (Holguín, Cuba) en blanco/gris claro, sin texturas: suelo, áreas, calles y edificios extruidos. El jugador camina en primera persona. Proyecto personal de aprendizaje, no se comparte.
El usuario trabaja SOLO desde un teléfono: nada de PC; todo se compila en GitHub Actions. No tiene conocimientos de programación: los pasos manuales se explican con nombres exactos de botones.

## Estructura
- `app/build.gradle.kts` — versión (`gameVersion`), paquete, firma.
- `app/src/main/java/com/claude/lospinossim3d/` — `MainActivity` (ventana), `GameRenderer` (OpenGL), `World` (carga malla y colisiones), `Player` (estado y movimiento), `ControlsView` (joystick/mirar/correr).
- `app/src/main/assets/map.bin` y `footprints.json` — GENERADOS por `tools/build_map.py` desde `data/lp.gpkg`.
- `tools/build_map.py` — convierte el mapa en malla 3D (`python3 tools/build_map.py data/lp.gpkg`; Python 3 + numpy). Solo hay que repetirlo si cambia el mapa o su aspecto.
- `.github/workflows/build.yml` — compilación, firma y publicación en Releases.
- `app/debug.keystore` — clave de firma fija (ver Firma).

## Cómo compilar
Se compila solo al subir a la rama `main` (o *Actions › Build APK › Run workflow*). El APK firmado queda en *Releases* como `LosPinosSim3D-<versión>.apk`; enlace: `https://github.com/angelycoss/Los-Pinos-Sim-3D/releases/download/v<versión>/LosPinosSim3D-<versión>.apk`.
No hay compilador local: tras cada subida hay que revisar el resultado (`gh run list`, `gh run view <id> --log-failed`) y corregir errores.

## Versionado
Primera versión 0.0.1; cada edición publicada sube el último número (0.0.2, 0.0.3…). Se cambia solo `gameVersion` en `app/build.gradle.kts`; el `versionCode` se calcula (mayor*10000+menor*100+parche) y siempre sube.

## Paquete
`com.claude.lospinossim3d`. NO CAMBIAR NUNCA (cambiarlo impide actualizar encima).

## Firma
Firma SENCILLA, decidida por el usuario (proyecto personal que no se comparte): todas las versiones se firman con la clave fija `app/debug.keystore` (contraseña `android`, alias `androiddebugkey`), que está en el repositorio. Así cada versión se instala encima de la anterior sin perder datos. Reglas: NO reemplazar ni regenerar `app/debug.keystore` (si cambia, no se podrá actualizar encima y habría que desinstalar). Esta clave es pública: cualquiera podría firmar una app que se instale como actualización de esta; no vale para publicar la app.

## Límite de archivos
Ningún archivo del repositorio puede pasar de 24 MB (el workflow lo comprueba y falla si ocurre). Reutilizar recursos; comprimir o dividir lo grande. Tamaños actuales: `map.bin` ≈ 2,4 MB, `data/lp.gpkg` ≈ 0,8 MB.

## Reglas que no deben romperse
- No cambiar el paquete ni `app/debug.keystore`. No quitar el límite de 24 MB.
- Subir la versión en cada publicación y actualizar este archivo.
- Ejes: x este, y arriba, z sur (norte = -z). Origen = Parque Los Pinos (20.89098, -75.81833).
- No decir que algo funciona sin verlo compilar; nunca se ha probado en un dispositivo salvo que el historial lo diga.
- Sin dependencias externas: APK pequeño.
- El mapa NO trae altura del terreno: el suelo es plano (`Player.groundAt`). Si se consigue un modelo de elevación, hay que añadirlo en `build_map.py` y en `groundAt`.

## Estado actual (0.0.1)
Mapa en 3D (suelo, áreas con tonos de gris, calles, agua, 740 edificios con altura estimada), niebla clara, caminar/correr, mirar, colisión con edificios. Todo blanco, sin texturas.

## Errores conocidos / límites
- Sin probar en dispositivo (solo compila en CI).
- Edificios sin patios interiores (solo el contorno exterior); alturas estimadas (3 m por piso).
- Las áreas se apilan por tamaño en 3 capas (puede haber parpadeo si se solapan en la misma capa).
- Sin relieve, sin cielo/sol dinámico, sin sonido.

## Historial de cambios
- 0.0.1 — Primera versión: mapa 3D blanco de Los Pinos, caminar con joystick, colisión con edificios, firma sencilla con clave fija del repositorio y publicación automática en Releases.
