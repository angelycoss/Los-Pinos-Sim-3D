package com.claude.lospinossim3d

import kotlin.math.cos
import kotlin.math.sin

/** Estado del jugador y entradas táctiles. Ejes: x = este, y = arriba, z = sur (norte = -z). */
object Player {
    @Volatile var x = 0f
    @Volatile var z = 0f
    @Volatile var yaw = 0f          // 0 = mirando al norte
    @Volatile var pitch = 0f
    @Volatile var moveX = 0f        // joystick: -1..1 (derecha +)
    @Volatile var moveY = 0f        // joystick: -1..1 (adelante +)
    @Volatile var run = false
    @Volatile var fire = false       // botón de disparo pulsado
    const val EYE = 1.7f
    const val WALK = 3.0f           // m/s
    const val RUN = 7.0f

    /** Altura del terreno en (x,z). El mapa no trae relieve: por ahora todo es plano. */
    fun groundAt(@Suppress("UNUSED_PARAMETER") x: Float, @Suppress("UNUSED_PARAMETER") z: Float): Float = 0f

    fun update(dt: Float, world: World) {
        val sp = (if (run) RUN else WALK) * dt
        val fx = sin(yaw); val fz = -cos(yaw)       // adelante
        val rx = cos(yaw); val rz = sin(yaw)        // derecha
        val dx = (fx * moveY + rx * moveX) * sp
        val dz = (fz * moveY + rz * moveX) * sp
        if (!world.blocked(x + dx, z)) x += dx
        if (!world.blocked(x, z + dz)) z += dz
    }
}
