package com.claude.lospinossim3d

import android.content.Context
import android.opengl.GLES20
import android.opengl.GLSurfaceView
import android.opengl.Matrix
import java.nio.FloatBuffer
import javax.microedition.khronos.egl.EGLConfig
import javax.microedition.khronos.opengles.GL10
import kotlin.math.cos
import kotlin.math.sin

class GameRenderer(private val ctx: Context) : GLSurfaceView.Renderer {
    private lateinit var world: World
    private var prog = 0
    private var aPos = 0; private var aNor = 0; private var aSh = 0; private var aCol = 0
    private var uMvp = 0; private var uEye = 0
    private val proj = FloatArray(16)
    private val proj2 = FloatArray(16)
    private val mv2 = FloatArray(16)
    private val mvp2 = FloatArray(16)
    private val dyn = VertBuf(6000)
    private val view = FloatArray(16)
    private val mvp = FloatArray(16)
    private var vbo = IntArray(0)
    private var ibo = IntArray(0)
    private var last = 0L

    private val vs = """
        uniform mat4 uMvp; uniform vec3 uEye;
        attribute vec3 aPos; attribute vec3 aNor; attribute float aSh; attribute vec3 aCol;
        varying float vLight; varying float vDist; varying vec3 vCol;
        void main() {
            gl_Position = uMvp * vec4(aPos, 1.0);
            vec3 L = normalize(vec3(0.45, 0.80, 0.40));
            vLight = aSh * (0.50 + 0.50 * max(dot(normalize(aNor), L), 0.0));
            vDist = distance(aPos, uEye);
            vCol = aCol;
        }""".trimIndent()
    private val fs = """
        precision mediump float;
        varying float vLight; varying float vDist; varying vec3 vCol;
        void main() {
            vec3 fog = vec3(0.93, 0.95, 0.97);
            float f = clamp((vDist - 150.0) / 450.0, 0.0, 1.0);
            gl_FragColor = vec4(mix(vCol * vLight, fog, f), 1.0);
        }""".trimIndent()

    private fun shader(type: Int, src: String): Int {
        val s = GLES20.glCreateShader(type)
        GLES20.glShaderSource(s, src); GLES20.glCompileShader(s)
        return s
    }

    override fun onSurfaceCreated(gl: GL10?, config: EGLConfig?) {
        GLES20.glClearColor(0.93f, 0.95f, 0.97f, 1f)
        GLES20.glEnable(GLES20.GL_DEPTH_TEST)
        GLES20.glDisable(GLES20.GL_CULL_FACE)
        prog = GLES20.glCreateProgram()
        GLES20.glAttachShader(prog, shader(GLES20.GL_VERTEX_SHADER, vs))
        GLES20.glAttachShader(prog, shader(GLES20.GL_FRAGMENT_SHADER, fs))
        GLES20.glLinkProgram(prog)
        aPos = GLES20.glGetAttribLocation(prog, "aPos")
        aNor = GLES20.glGetAttribLocation(prog, "aNor")
        aSh = GLES20.glGetAttribLocation(prog, "aSh")
        aCol = GLES20.glGetAttribLocation(prog, "aCol")
        uMvp = GLES20.glGetUniformLocation(prog, "uMvp")
        uEye = GLES20.glGetUniformLocation(prog, "uEye")
        world = World(ctx)
        Sfx.init(ctx)
        val n = world.chunks.size
        vbo = IntArray(n); ibo = IntArray(n)
        GLES20.glGenBuffers(n, vbo, 0); GLES20.glGenBuffers(n, ibo, 0)
        for (i in 0 until n) {
            val c = world.chunks[i]
            GLES20.glBindBuffer(GLES20.GL_ARRAY_BUFFER, vbo[i])
            GLES20.glBufferData(GLES20.GL_ARRAY_BUFFER, c.nv * 40, c.verts, GLES20.GL_STATIC_DRAW)
            GLES20.glBindBuffer(GLES20.GL_ELEMENT_ARRAY_BUFFER, ibo[i])
            GLES20.glBufferData(GLES20.GL_ELEMENT_ARRAY_BUFFER, c.ni * 2, c.idx, GLES20.GL_STATIC_DRAW)
        }
        last = System.nanoTime()
    }

    override fun onSurfaceChanged(gl: GL10?, w: Int, h: Int) {
        GLES20.glViewport(0, 0, w, h)
        Matrix.perspectiveM(proj, 0, 65f, w.toFloat() / h.toFloat(), 0.5f, 1200f)
        Matrix.perspectiveM(proj2, 0, 55f, w.toFloat() / h.toFloat(), 0.02f, 10f)
    }

    override fun onDrawFrame(gl: GL10?) {
        val now = System.nanoTime()
        val dt = ((now - last) / 1e9f).coerceIn(0f, 0.1f)
        last = now
        Player.update(dt, world)
        Gun.update(dt, world)
        GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT or GLES20.GL_DEPTH_BUFFER_BIT)

        val ex = Player.x
        val ez = Player.z
        val ey = Player.groundAt(ex, ez) + Player.EYE
        val yaw = Player.yaw; val pit = Player.pitch
        val dx = sin(yaw) * cos(pit); val dy = sin(pit); val dz = -cos(yaw) * cos(pit)
        Matrix.setLookAtM(view, 0, ex, ey, ez, ex + dx, ey + dy, ez + dz, 0f, 1f, 0f)
        Matrix.multiplyMM(mvp, 0, proj, 0, view, 0)

        GLES20.glUseProgram(prog)
        GLES20.glUniformMatrix4fv(uMvp, 1, false, mvp, 0)
        GLES20.glUniform3f(uEye, ex, ey, ez)
        for (i in vbo.indices) {
            val c = world.chunks[i]
            GLES20.glBindBuffer(GLES20.GL_ARRAY_BUFFER, vbo[i])
            GLES20.glEnableVertexAttribArray(aPos); GLES20.glEnableVertexAttribArray(aNor); GLES20.glEnableVertexAttribArray(aSh); GLES20.glEnableVertexAttribArray(aCol)
            GLES20.glVertexAttribPointer(aPos, 3, GLES20.GL_FLOAT, false, 40, 0)
            GLES20.glVertexAttribPointer(aNor, 3, GLES20.GL_FLOAT, false, 40, 12)
            GLES20.glVertexAttribPointer(aSh, 1, GLES20.GL_FLOAT, false, 40, 24)
            GLES20.glVertexAttribPointer(aCol, 3, GLES20.GL_FLOAT, false, 40, 28)
            GLES20.glBindBuffer(GLES20.GL_ELEMENT_ARRAY_BUFFER, ibo[i])
            GLES20.glDrawElements(GLES20.GL_TRIANGLES, c.ni, GLES20.GL_UNSIGNED_SHORT, 0)
        }
        // estelas e impactos (mundo)
        Gun.buildEffects(dyn)
        if (dyn.count > 0) drawArrays(dyn.fb, dyn.count)
        // el AK (espacio de cámara; se borra la profundidad para que no se meta en las paredes)
        GLES20.glClear(GLES20.GL_DEPTH_BUFFER_BIT)
        val bob = kotlin.math.sin(Gun.walkT) * 0.006f
        val rc = Gun.recoil
        Matrix.setIdentityM(mv2, 0)
        Matrix.translateM(mv2, 0, 0.19f + bob, -0.19f + kotlin.math.abs(bob) * 0.5f + rc * 0.006f, -0.34f + rc * 0.045f)
        Matrix.rotateM(mv2, 0, rc * 2.5f, 1f, 0f, 0f)
        Matrix.multiplyMM(mvp2, 0, proj2, 0, mv2, 0)
        GLES20.glUniformMatrix4fv(uMvp, 1, false, mvp2, 0)
        GLES20.glUniform3f(uEye, 0f, 0f, 0f)
        drawArrays(Gun.model.fb, Gun.model.count)
        if (Gun.flash > 0f) drawArrays(Gun.flashBuf.fb, Gun.flashBuf.count)
    }

    private fun drawArrays(buf: FloatBuffer, count: Int) {
        GLES20.glBindBuffer(GLES20.GL_ARRAY_BUFFER, 0)
        GLES20.glBindBuffer(GLES20.GL_ELEMENT_ARRAY_BUFFER, 0)
        GLES20.glEnableVertexAttribArray(aPos); GLES20.glEnableVertexAttribArray(aNor); GLES20.glEnableVertexAttribArray(aSh); GLES20.glEnableVertexAttribArray(aCol)
        buf.position(0); GLES20.glVertexAttribPointer(aPos, 3, GLES20.GL_FLOAT, false, 40, buf)
        buf.position(3); GLES20.glVertexAttribPointer(aNor, 3, GLES20.GL_FLOAT, false, 40, buf)
        buf.position(6); GLES20.glVertexAttribPointer(aSh, 1, GLES20.GL_FLOAT, false, 40, buf)
        buf.position(7); GLES20.glVertexAttribPointer(aCol, 3, GLES20.GL_FLOAT, false, 40, buf)
        GLES20.glDrawArrays(GLES20.GL_TRIANGLES, 0, count)
        buf.position(0)
    }
}
