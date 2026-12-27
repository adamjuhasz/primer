package org.primer.book

import android.app.Activity
import android.app.Application
import android.app.Service
import android.content.ComponentName
import android.content.Intent
import android.content.ServiceConnection
import android.os.Binder
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.Parcel
import android.os.Process
import android.os.SystemClock
import android.view.ViewTreeObserver
import java.io.FileDescriptor
import java.io.PrintWriter

private const val PERIOD = 2_000L
private const val TIMEOUT = 12_000L
private const val PULSE = IBinder.FIRST_CALL_TRANSACTION
private const val EXPIRED = PULSE + 1

private fun IBinder.send(code: Int, token: IBinder? = null) {
    val data = Parcel.obtain()
    try {
        if (token != null) data.writeStrongBinder(token)
        transact(code, data, null, IBinder.FLAG_ONEWAY)
    } catch (_: android.os.RemoteException) {
        // Android reconnects a lost binding. No stale callback may stop a new reader.
    } finally {
        data.recycle()
    }
}

/** Lives with HOME. No polling during sleep, foreground notification or wake lock. */
class HeartbeatService : Service() {
    private val main = Handler(Looper.getMainLooper())
    private var endpoint: IBinder? = null
    private var current: IBinder? = null
    private var beats = 0L
    private val expiry = Runnable {
        val target = current ?: return@Runnable
        if (target.isBinderAlive && runCatching { lockedAndAwake() }.getOrDefault(false)) {
            // Only the registered reader can terminate itself. Never signal a numeric remote PID.
            target.send(EXPIRED)
        }
    }

    override fun onBind(intent: Intent): IBinder {
        val connection = object : Binder() {
            override fun onTransact(code: Int, data: Parcel, reply: Parcel?, flags: Int): Boolean {
                if (code != PULSE) return super.onTransact(code, data, reply, flags)
                if (getCallingUid() != Process.myUid() || getCallingPid() == Process.myPid()) return false
                val token = data.readStrongBinder() ?: return false
                main.post {
                    if (endpoint === this && token.isBinderAlive) {
                        current = token
                        beats++
                        main.removeCallbacks(expiry)
                        main.postDelayed(expiry, TIMEOUT)
                    }
                }
                return true
            }
        }
        endpoint = connection
        return connection
    }

    override fun onUnbind(intent: Intent): Boolean {
        main.removeCallbacks(expiry)
        endpoint = null
        current = null
        return false
    }

    override fun dump(fd: FileDescriptor, writer: PrintWriter, args: Array<out String>) {
        writer.println("Primer heartbeat armed=${current != null} beats=$beats")
    }
}

/** A fresh Binder per focus interval makes delayed timeout messages harmless. */
private class ReadingSession(private val reader: BookActivity) : ServiceConnection, Runnable {
    private val main = Handler(Looper.getMainLooper())
    private var remote: IBinder? = null
    @Volatile private var active = false
    @Volatile private var lastBeat = 0L
    private val token = object : Binder() {
        override fun onTransact(code: Int, data: Parcel, reply: Parcel?, flags: Int): Boolean {
            if (code != EXPIRED) return super.onTransact(code, data, reply, flags)
            if (getCallingUid() != Process.myUid()) return false
            // Runs on the reader's Binder pool even if the UI looper has stalled.
            if (active && SystemClock.uptimeMillis() - lastBeat >= TIMEOUT &&
                runCatching { reader.lockedAndAwake() }.getOrDefault(false) && active &&
                SystemClock.uptimeMillis() - lastBeat >= TIMEOUT) {
                Process.killProcess(Process.myPid())
            }
            return true
        }
    }

    fun open() {
        active = reader.bindService(Intent(reader, HeartbeatService::class.java), this, Service.BIND_AUTO_CREATE)
    }

    override fun onServiceConnected(name: ComponentName, service: IBinder) {
        if (!active) return
        remote = service
        run()
    }

    override fun run() {
        if (!active || remote == null) return
        lastBeat = SystemClock.uptimeMillis()
        remote?.send(PULSE, token)
        main.removeCallbacks(this)
        main.postDelayed(this, PERIOD)
    }

    override fun onServiceDisconnected(name: ComponentName) {
        main.removeCallbacks(this)
        remote = null
    }

    fun close() {
        if (!active) return
        active = false
        main.removeCallbacks(this)
        remote = null
        reader.unbindService(this)
    }
}

class StockApplication : Application(), Application.ActivityLifecycleCallbacks {
    private var book: BookActivity? = null
    private var session: ReadingSession? = null
    private val focus = ViewTreeObserver.OnWindowFocusChangeListener { focused ->
        session?.close()
        session = null
        val reader = book
        if (focused && reader != null && runCatching { reader.lockedAndAwake() }.getOrDefault(false)) {
            session = ReadingSession(reader).also { it.open() }
        }
    }
    override fun onCreate() {
        super.onCreate()
        if (getProcessName() == "$packageName:reader") registerActivityLifecycleCallbacks(this)
    }
    override fun onActivityResumed(activity: Activity) {
        if (activity !is BookActivity) return
        book = activity
        activity.window.decorView.viewTreeObserver.addOnWindowFocusChangeListener(focus)
        if (activity.hasWindowFocus()) focus.onWindowFocusChanged(true)
    }
    override fun onActivityPaused(activity: Activity) {
        if (activity !== book) return
        activity.window.decorView.viewTreeObserver.removeOnWindowFocusChangeListener(focus)
        focus.onWindowFocusChanged(false)
        book = null
    }
    override fun onActivityStarted(activity: Activity) = Unit
    override fun onActivityStopped(activity: Activity) = Unit
    override fun onActivityCreated(activity: Activity, state: Bundle?) = Unit
    override fun onActivityDestroyed(activity: Activity) = Unit
    override fun onActivitySaveInstanceState(activity: Activity, state: Bundle) = Unit
}
