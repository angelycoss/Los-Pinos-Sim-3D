package com.claude.lospinossim3d

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.view.MotionEvent
import android.view.View
import kotlin.math.hypot

/** Capa transparente con los controles: joystick (izquierda), mirar arrastrando (derecha) y botón de correr. */
class ControlsView(ctx: Context, private val versionText: String) : View(ctx) {
    private val d = resources.displayMetrics.density
    private val p = Paint(Paint.ANTI_ALIAS_FLAG)
    private var joyId = -1; private var joyCx = 0f; private var joyCy = 0f; private var joyX = 0f; private var joyY = 0f
    private var lookId = -1; private var lookX = 0f; private var lookY = 0f
    private var runId = -1
    private var fireId = -1
    private val joyR = 60f * d

    private fun runCx() = width - 175f * d
    private fun runCy() = height - 55f * d
    private fun runR() = 32f * d
    private fun fireCx() = width - 80f * d
    private fun fireCy() = height - 85f * d
    private fun fireR() = 44f * d

    override fun onTouchEvent(e: MotionEvent): Boolean {
        val i = e.actionIndex
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN, MotionEvent.ACTION_POINTER_DOWN -> {
                val id = e.getPointerId(i); val x = e.getX(i); val y = e.getY(i)
                if (hypot(x - fireCx(), y - fireCy()) < fireR() * 1.3f) { fireId = id; Player.fire = true }
                else if (hypot(x - runCx(), y - runCy()) < runR() * 1.4f) { runId = id; Player.run = true }
                else if (x < width * 0.45f && joyId < 0) { joyId = id; joyCx = x; joyCy = y; joyX = x; joyY = y }
                else if (lookId < 0) { lookId = id; lookX = x; lookY = y }
            }
            MotionEvent.ACTION_MOVE -> for (k in 0 until e.pointerCount) {
                val id = e.getPointerId(k); val x = e.getX(k); val y = e.getY(k)
                if (id == joyId) {
                    var dx = x - joyCx; var dy = y - joyCy
                    val l = hypot(dx, dy)
                    if (l > joyR) { dx *= joyR / l; dy *= joyR / l }
                    joyX = joyCx + dx; joyY = joyCy + dy
                    Player.moveX = dx / joyR; Player.moveY = -dy / joyR
                } else if (id == lookId) {
                    Player.yaw += (x - lookX) * 0.0035f
                    Player.pitch = (Player.pitch - (y - lookY) * 0.0035f).coerceIn(-1.3f, 1.3f)
                    lookX = x; lookY = y
                }
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_POINTER_UP, MotionEvent.ACTION_CANCEL -> {
                val id = e.getPointerId(i)
                if (e.actionMasked == MotionEvent.ACTION_CANCEL) { joyId = -1; lookId = -1; runId = -1; fireId = -1; Player.fire = false; Player.run = false; Player.moveX = 0f; Player.moveY = 0f }
                if (id == joyId) { joyId = -1; Player.moveX = 0f; Player.moveY = 0f }
                if (id == lookId) lookId = -1
                if (id == runId) { runId = -1; Player.run = false }
                if (id == fireId) { fireId = -1; Player.fire = false }
            }
        }
        invalidate()
        return true
    }

    override fun onDraw(c: Canvas) {
        p.style = Paint.Style.STROKE; p.strokeWidth = 2f * d; p.color = Color.argb(150, 60, 60, 60)
        if (joyId >= 0) {
            c.drawCircle(joyCx, joyCy, joyR, p)
            p.style = Paint.Style.FILL; p.color = Color.argb(120, 60, 60, 60); c.drawCircle(joyX, joyY, 24f * d, p)
        } else {
            c.drawCircle(90f * d, height - 90f * d, joyR, p)
        }
        p.style = Paint.Style.STROKE; p.color = Color.argb(150, 60, 60, 60)
        c.drawCircle(runCx(), runCy(), runR(), p)
        p.style = Paint.Style.STROKE; p.color = Color.argb(if (Player.fire) 230 else 150, 160, 40, 30)
        c.drawCircle(fireCx(), fireCy(), fireR(), p)
        p.style = Paint.Style.FILL; p.textSize = 13f * d; p.textAlign = Paint.Align.CENTER
        p.color = Color.argb(if (Player.fire) 255 else 170, 160, 40, 30)
        c.drawText("FUEGO", fireCx(), fireCy() + 5f * d, p)
        p.color = Color.argb(200, 40, 40, 40)
        c.drawLine(width / 2f - 8f * d, height / 2f, width / 2f - 3f * d, height / 2f, p); c.drawLine(width / 2f + 3f * d, height / 2f, width / 2f + 8f * d, height / 2f, p)
        c.drawLine(width / 2f, height / 2f - 8f * d, width / 2f, height / 2f - 3f * d, p); c.drawLine(width / 2f, height / 2f + 3f * d, width / 2f, height / 2f + 8f * d, p)
        p.style = Paint.Style.FILL; p.textSize = 12f * d; p.textAlign = Paint.Align.CENTER
        p.color = Color.argb(if (Player.run) 255 else 160, 60, 60, 60)
        c.drawText("CORRER", runCx(), runCy() + 4f * d, p)
        p.textAlign = Paint.Align.LEFT; p.color = Color.argb(200, 40, 40, 40)
        c.drawText("Villanueva Warfare 3D  $versionText   x=%.0f z=%.0f".format(Player.x, Player.z), 10f * d, 20f * d, p)
        postInvalidateDelayed(200)
    }
}
