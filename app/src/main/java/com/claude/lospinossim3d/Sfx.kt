package com.claude.lospinossim3d

import android.content.Context
import android.media.AudioAttributes
import android.media.SoundPool

/** Efectos de sonido (WAV en assets/sfx, generados por tools/make_sfx.py). */
object Sfx {
    private var pool: SoundPool? = null
    private var shotId = 0

    fun init(ctx: Context) {
        if (pool != null) return
        try {
            val sp = SoundPool.Builder().setMaxStreams(6)
                .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_GAME)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()).build()
            shotId = sp.load(ctx.assets.openFd("sfx/shot.wav"), 1)
            pool = sp
        } catch (e: Exception) { }
    }

    fun shot() {
        pool?.play(shotId, 0.9f, 0.9f, 1, 0, 0.95f + Math.random().toFloat() * 0.1f)
    }
}
