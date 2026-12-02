package com.claude.lospinossim3d

import android.content.Context
import org.json.JSONArray
import java.nio.ByteBuffer
import java.nio.ByteOrder

/** Un trozo de malla: vértices (x y z nx ny nz sombra r g b) e índices de 16 bits. */
class Chunk(val verts: ByteBuffer, val nv: Int, val idx: ByteBuffer, val ni: Int)

/** Carga map.bin (malla), footprints.json (colisiones con edificios) y meta.json (punto de inicio). */
class World(ctx: Context) {
    val chunks = ArrayList<Chunk>()
    private val polys = ArrayList<FloatArray>()
    private val box = ArrayList<FloatArray>()      // minX, minZ, maxX, maxZ
    private val heights = ArrayList<Float>()       // altura de cada edificio (m)

    init {
        val bytes = ctx.assets.open("map.bin").use { it.readBytes() }
        val bb = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        bb.position(4)
        val n = bb.int
        for (c in 0 until n) {
            val nv = bb.int; val ni = bb.int
            val vb = ByteBuffer.allocateDirect(nv * 40).order(ByteOrder.nativeOrder())
            for (k in 0 until nv * 10) vb.putFloat(bb.float)
            vb.position(0)
            val ib = ByteBuffer.allocateDirect(ni * 2).order(ByteOrder.nativeOrder())
            for (k in 0 until ni) ib.putShort(bb.short)
            ib.position(0)
            chunks.add(Chunk(vb, nv, ib, ni))
        }
        try {
            val m = org.json.JSONObject(ctx.assets.open("meta.json").use { String(it.readBytes()) })
            Player.x = m.getDouble("startX").toFloat(); Player.z = m.getDouble("startZ").toFloat()
        } catch (e: Exception) { }
        val js = JSONArray(ctx.assets.open("footprints.json").use { String(it.readBytes()) })
        for (i in 0 until js.length()) {
            val a = js.getJSONArray(i)
            val raw = FloatArray(a.length()) { a.getDouble(it).toFloat() }
            val odd = raw.size % 2 == 1                  // si sobra un número, es la altura del edificio
            val f = if (odd) raw.copyOf(raw.size - 1) else raw
            heights.add(if (odd) raw[raw.size - 1] else 99f)
            polys.add(f)
            var x0 = Float.MAX_VALUE; var z0 = Float.MAX_VALUE; var x1 = -Float.MAX_VALUE; var z1 = -Float.MAX_VALUE
            var k = 0
            while (k < f.size) {
                x0 = minOf(x0, f[k]); x1 = maxOf(x1, f[k]); z0 = minOf(z0, f[k + 1]); z1 = maxOf(z1, f[k + 1]); k += 2
            }
            box.add(floatArrayOf(x0 - 0.4f, z0 - 0.4f, x1 + 0.4f, z1 + 0.4f))
        }
    }

    /** ¿Hay un edificio en ese punto? (con un margen de unos 40 cm alrededor del contorno) */
    fun blocked(x: Float, z: Float): Boolean {
        for (i in polys.indices) {
            val b = box[i]
            if (x < b[0] || x > b[2] || z < b[1] || z > b[3]) continue
            if (inside(polys[i], x, z)) return true
        }
        return false
    }

    /** Altura del edificio en ese punto (0 si no hay). */
    fun heightAt(x: Float, z: Float): Float {
        for (i in polys.indices) {
            val b = box[i]
            if (x < b[0] || x > b[2] || z < b[1] || z > b[3]) continue
            if (inside(polys[i], x, z)) return heights[i]
        }
        return 0f
    }

    /** Distancia a la que un rayo choca con el suelo o un edificio; -1 si no choca dentro de `max`. */
    fun rayHit(ox: Float, oy: Float, oz: Float, dx: Float, dy: Float, dz: Float, max: Float): Float {
        var t = 0.5f
        while (t < max) {
            val x = ox + dx * t; val y = oy + dy * t; val z = oz + dz * t
            if (y <= 0f) return if (dy < 0f) minOf(max, oy / -dy) else t
            val h = heightAt(x, z)
            if (h > 0f && y <= h) return t
            t += 0.4f
        }
        return -1f
    }

    private fun inside(p: FloatArray, x: Float, z: Float): Boolean {
        var c = false
        val n = p.size / 2
        var j = n - 1
        for (i in 0 until n) {
            val xi = p[2 * i]; val zi = p[2 * i + 1]; val xj = p[2 * j]; val zj = p[2 * j + 1]
            if ((zi > z) != (zj > z) && x < (xj - xi) * (z - zi) / (zj - zi) + xi) c = !c
            j = i
        }
        return c
    }
}
