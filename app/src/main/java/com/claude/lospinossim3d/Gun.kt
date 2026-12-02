package com.claude.lospinossim3d

import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

/** Lista de vértices (x y z nx ny nz sombra r g b) para dibujar con glDrawArrays. */
class VertBuf(maxVerts: Int) {
    val fb: FloatBuffer = ByteBuffer.allocateDirect(maxVerts * 40).order(ByteOrder.nativeOrder()).asFloatBuffer()
    var count = 0
    private val cap = maxVerts
    fun clear() { fb.clear(); count = 0 }
    private fun v(x: Float, y: Float, z: Float, nx: Float, ny: Float, nz: Float, sh: Float, r: Float, g: Float, b: Float) {
        if (count >= cap) return
        fb.put(x); fb.put(y); fb.put(z); fb.put(nx); fb.put(ny); fb.put(nz); fb.put(sh); fb.put(r); fb.put(g); fb.put(b); count++
    }
    fun quad(a: FloatArray, b: FloatArray, c: FloatArray, d: FloatArray, n: FloatArray, sh: Float, r: Float, g: Float, bl: Float) {
        v(a[0], a[1], a[2], n[0], n[1], n[2], sh, r, g, bl); v(b[0], b[1], b[2], n[0], n[1], n[2], sh, r, g, bl); v(c[0], c[1], c[2], n[0], n[1], n[2], sh, r, g, bl)
        v(a[0], a[1], a[2], n[0], n[1], n[2], sh, r, g, bl); v(c[0], c[1], c[2], n[0], n[1], n[2], sh, r, g, bl); v(d[0], d[1], d[2], n[0], n[1], n[2], sh, r, g, bl)
    }
    private fun p(x: Float, y: Float, z: Float) = floatArrayOf(x, y, z)
    fun box(x0: Float, y0: Float, z0: Float, x1: Float, y1: Float, z1: Float, sh: Float, r: Float, g: Float, b: Float) {
        quad(p(x0, y0, z1), p(x1, y0, z1), p(x1, y1, z1), p(x0, y1, z1), floatArrayOf(0f, 0f, 1f), sh, r, g, b)
        quad(p(x1, y0, z0), p(x0, y0, z0), p(x0, y1, z0), p(x1, y1, z0), floatArrayOf(0f, 0f, -1f), sh, r, g, b)
        quad(p(x1, y0, z1), p(x1, y0, z0), p(x1, y1, z0), p(x1, y1, z1), floatArrayOf(1f, 0f, 0f), sh, r, g, b)
        quad(p(x0, y0, z0), p(x0, y0, z1), p(x0, y1, z1), p(x0, y1, z0), floatArrayOf(-1f, 0f, 0f), sh, r, g, b)
        quad(p(x0, y1, z1), p(x1, y1, z1), p(x1, y1, z0), p(x0, y1, z0), floatArrayOf(0f, 1f, 0f), sh, r, g, b)
        quad(p(x0, y0, z0), p(x1, y0, z0), p(x1, y0, z1), p(x0, y0, z1), floatArrayOf(0f, -1f, 0f), sh, r, g, b)
    }
}

/** El AK del jugador: modelo blanco/gris sin texturas (como el mapa), disparo automático y munición infinita. */
object Gun {
    const val RATE = 0.095f          // segundos entre disparos (≈ 10 por segundo)
    const val RANGE = 150f

    val model = VertBuf(600)
    val flashBuf = VertBuf(24)
    var cooldown = 0f
    var flash = 0f
    var recoil = 0f
    var walkT = 0f
    class Tracer(val x0: Float, val y0: Float, val z0: Float, val x1: Float, val y1: Float, val z1: Float, var life: Float)
    class Puff(val x: Float, val y: Float, val z: Float, var life: Float)
    val tracers = ArrayList<Tracer>()
    val puffs = ArrayList<Puff>()

    init {
        // Coordenadas del arma: x derecha, y arriba, -z hacia adelante. Todo en grises/blanco.
        val w = 0.88f; val m = 0.55f; val d = 0.38f; val g = 0.72f
        model.box(-0.025f, -0.035f, -0.30f, 0.025f, 0.035f, 0.10f, 1f, w, w, w)          // caja del mecanismo
        model.box(-0.021f, 0.035f, -0.28f, 0.021f, 0.050f, 0.05f, 1f, w, w, w)           // tapa
        model.box(-0.009f, 0.005f, -0.70f, 0.009f, 0.023f, -0.30f, 1f, d, d, d)          // cañón
        model.box(-0.030f, -0.025f, -0.50f, 0.030f, 0.030f, -0.30f, 1f, g, g, g)         // guardamanos
        model.box(-0.008f, 0.030f, -0.55f, 0.008f, 0.045f, -0.30f, 1f, d, d, d)          // tubo de gases
        model.box(-0.004f, 0.023f, -0.69f, 0.004f, 0.050f, -0.67f, 1f, d, d, d)          // mira delantera
        model.box(-0.012f, 0.003f, -0.74f, 0.012f, 0.027f, -0.70f, 1f, d, d, d)          // freno de boca
        model.box(-0.020f, -0.100f, -0.19f, 0.020f, -0.035f, -0.13f, 1f, m, m, m)        // cargador (curvo, 2 tramos)
        model.box(-0.020f, -0.170f, -0.25f, 0.020f, -0.100f, -0.17f, 1f, m, m, m)
        model.box(-0.018f, -0.085f, 0.030f, 0.018f, -0.035f, 0.075f, 1f, g, g, g)        // empuñadura
        model.box(-0.018f, -0.130f, 0.050f, 0.018f, -0.085f, 0.095f, 1f, g, g, g)
        model.box(-0.020f, -0.050f, 0.10f, 0.020f, 0.030f, 0.34f, 1f, g, g, g)           // culata
        model.box(-0.030f, -0.150f, 0.00f, 0.030f, -0.070f, 0.07f, 1f, 0.8f, 0.8f, 0.8f) // mano derecha
        model.box(-0.095f, -0.110f, -0.52f, 0.000f, -0.030f, -0.30f, 1f, 0.8f, 0.8f, 0.8f) // mano izquierda
        // fogonazo (estrella de dos planos, en la boca del cañón)
        val z = -0.80f; val s = 0.07f
        flashBuf.quad(floatArrayOf(-s, 0.015f, z), floatArrayOf(s, 0.015f, z), floatArrayOf(s * 0.5f, 0.015f, z - 0.13f), floatArrayOf(-s * 0.5f, 0.015f, z - 0.13f), floatArrayOf(0f, 1f, 0f), 2.5f, 1f, 0.85f, 0.45f)
        flashBuf.quad(floatArrayOf(0f, 0.015f - s, z), floatArrayOf(0f, 0.015f + s, z), floatArrayOf(0f, 0.015f + s * 0.5f, z - 0.13f), floatArrayOf(0f, 0.015f - s * 0.5f, z - 0.13f), floatArrayOf(1f, 0f, 0f), 2.5f, 1f, 0.85f, 0.45f)
    }

    fun update(dt: Float, world: World) {
        cooldown -= dt
        if (flash > 0f) flash -= dt
        if (recoil > 0f) recoil = (recoil - dt * 9f).coerceAtLeast(0f)
        val mv = sqrt(Player.moveX * Player.moveX + Player.moveY * Player.moveY).coerceAtMost(1f)
        walkT += dt * (if (Player.run) 12f else 8f) * mv
        val i1 = tracers.iterator(); while (i1.hasNext()) { val t = i1.next(); t.life -= dt; if (t.life <= 0f) i1.remove() }
        val i2 = puffs.iterator(); while (i2.hasNext()) { val t = i2.next(); t.life -= dt; if (t.life <= 0f) i2.remove() }
        if (Player.fire && cooldown <= 0f) { cooldown = RATE; shoot(world) }
    }

    private fun shoot(world: World) {
        val yaw = Player.yaw; val pit = Player.pitch
        val cy = cos(yaw); val sy = sin(yaw); val cp = cos(pit); val sp = sin(pit)
        val fx = sy * cp; val fy = sp; val fz = -cy * cp
        val rx = cy; val rz = sy
        val ux = -sy * sp; val uy = cp; val uz = cy * sp
        val ex = Player.x; val ey = Player.groundAt(Player.x, Player.z) + Player.EYE; val ez = Player.z
        val jx = (Math.random().toFloat() - 0.5f) * 0.008f; val jy = (Math.random().toFloat() - 0.5f) * 0.008f
        var dx = fx + rx * jx + ux * jy; var dy = fy + uy * jy; var dz = fz + rz * jx + uz * jy
        val l = sqrt(dx * dx + dy * dy + dz * dz); dx /= l; dy /= l; dz /= l
        val t = world.rayHit(ex, ey, ez, dx, dy, dz, RANGE)
        val dist = if (t > 0f) t else RANGE
        val mx = ex + rx * 0.18f - ux * 0.12f + fx * 0.95f
        val my = ey - uy * 0.12f + fy * 0.95f
        val mz = ez + rz * 0.18f - uz * 0.12f + fz * 0.95f
        tracers.add(Tracer(mx, my, mz, ex + dx * dist, ey + dy * dist, ez + dz * dist, 0.07f))
        if (t > 0f) puffs.add(Puff(ex + dx * (dist - 0.1f), ey + dy * (dist - 0.1f), ez + dz * (dist - 0.1f), 0.35f))
        flash = 0.05f
        recoil = 1f
        Player.pitch = (Player.pitch + 0.0035f).coerceAtMost(1.3f)
        Sfx.shot()
    }

    /** Estelas y nubecitas de impacto, en el espacio del mundo. */
    fun buildEffects(out: VertBuf) {
        out.clear()
        for (t in tracers) {
            val dx = t.x1 - t.x0; val dy = t.y1 - t.y0; val dz = t.z1 - t.z0
            val l = sqrt(dx * dx + dy * dy + dz * dz); if (l < 0.01f) continue
            val nx = dx / l; val ny = dy / l; val nz = dz / l
            var ax = ny * 0f - nz * 1f; var ay = nz * 0f - nx * 0f; var az = nx * 1f - ny * 0f      // dir x (0,1,0)
            var al = sqrt(ax * ax + ay * ay + az * az)
            if (al < 0.001f) { ax = 1f; ay = 0f; az = 0f; al = 1f }
            ax /= al; ay /= al; az /= al
            val bx = ny * az - nz * ay; val by = nz * ax - nx * az; val bz = nx * ay - ny * ax
            val w = 0.02f
            out.quad(floatArrayOf(t.x0 - ax * w, t.y0 - ay * w, t.z0 - az * w), floatArrayOf(t.x0 + ax * w, t.y0 + ay * w, t.z0 + az * w),
                floatArrayOf(t.x1 + ax * w, t.y1 + ay * w, t.z1 + az * w), floatArrayOf(t.x1 - ax * w, t.y1 - ay * w, t.z1 - az * w), floatArrayOf(0f, 1f, 0f), 2.5f, 1f, 0.9f, 0.5f)
            out.quad(floatArrayOf(t.x0 - bx * w, t.y0 - by * w, t.z0 - bz * w), floatArrayOf(t.x0 + bx * w, t.y0 + by * w, t.z0 + bz * w),
                floatArrayOf(t.x1 + bx * w, t.y1 + by * w, t.z1 + bz * w), floatArrayOf(t.x1 - bx * w, t.y1 - by * w, t.z1 - bz * w), floatArrayOf(0f, 1f, 0f), 2.5f, 1f, 0.9f, 0.5f)
        }
        for (p in puffs) {
            val k = 0.10f + (0.35f - p.life) * 0.5f
            out.box(p.x - k, p.y - k, p.z - k, p.x + k, p.y + k, p.z + k, 1f, 0.85f, 0.85f, 0.82f)
        }
    }
}
