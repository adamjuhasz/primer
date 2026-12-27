package org.primer.book

import android.app.Activity
import android.app.ActivityManager
import android.app.KeyguardManager
import android.app.admin.DevicePolicyManager
import android.content.BroadcastReceiver
import android.content.IntentFilter
import android.os.Build
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.os.PowerManager
import android.os.SystemClock
import android.os.UserManager
import android.provider.Settings
import android.view.KeyEvent
import android.view.WindowInsets
import android.widget.ImageView
import android.window.OnBackInvokedDispatcher
import org.primer.policy.Kiosk
import primer.Event
import primer.RecoveryBudget
import primer.content.PageSource

internal fun Context.lockedAndAwake(): Boolean {
    val policy = getSystemService(DevicePolicyManager::class.java)
    val home = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME)
    return applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE == 0 &&
        getSystemService(PowerManager::class.java).isInteractive &&
        getSystemService(UserManager::class.java).isUserUnlocked &&
        !getSystemService(KeyguardManager::class.java).isKeyguardLocked &&
        policy.isDeviceOwnerApp(packageName) && policy.isLockTaskPermitted(packageName) &&
        home.resolveActivity(packageManager) == ComponentName(this, HomeActivity::class.java) &&
        getSystemService(ActivityManager::class.java).lockTaskModeState == ActivityManager.LOCK_TASK_MODE_LOCKED
}

/** Keep a minimal, locked task root underneath the private reader. */
class HomeActivity : Activity() {
    private var resumed = false
    private var pending = false
    private var attempt = 0

    private val retry = Runnable { ensureReader() }
    private val cooldown = Runnable {
        pending = false
        ensureReader()
    }
    private val unlocked = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (intent.action == Intent.ACTION_USER_UNLOCKED) ensureReader()
        }
    }

    override fun onCreate(state: android.os.Bundle?) {
        super.onCreate(state)
        // Keep a static, noninteractive book visible during crash recovery and backoff.
        setContentView(ImageView(this).apply {
            setImageResource(R.drawable.icon)
            scaleType = ImageView.ScaleType.CENTER
        })
        if (Build.VERSION.SDK_INT >= 33) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) {}
        }
        // The HOME process starts before credential-protected book storage is usable.
        val filter = IntentFilter(Intent.ACTION_USER_UNLOCKED)
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(unlocked, filter, RECEIVER_NOT_EXPORTED)
        else registerReceiver(unlocked, filter)
    }

    override fun onDestroy() {
        unregisterReceiver(unlocked)
        super.onDestroy()
    }

    override fun onResume() {
        super.onResume()
        resumed = true
        // Allow a bounded keyguard transition even when focus precedes unlock.
        for (delay in listOf(750L, 2500L, 5000L, 8000L)) window.decorView.postDelayed(retry, delay)
        ensureReader()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) {
            window.insetsController?.hide(WindowInsets.Type.systemBars())
            ensureReader()
        }
    }

    override fun onPause() {
        window.decorView.removeCallbacks(retry)
        window.decorView.removeCallbacks(cooldown)
        resumed = false
        pending = false
        attempt++
        super.onPause()
    }

    private fun ensureReader() {
        if (!resumed || pending || !hasWindowFocus() ||
            !getSystemService(UserManager::class.java).isUserUnlocked) return
        val generation = ++attempt
        fun launch(locked: Boolean) {
            if (!locked || !resumed || pending || generation != attempt || !hasWindowFocus()) return
            if (!runCatching { lockedAndAwake() }.getOrDefault(false)) return
            pending = true
            // Write the retry limit before launching. A failed write leaves the safe root visible.
            Thread({
                val delay = runCatching { reserveLaunch() }.getOrNull()
                runOnUiThread {
                    if (generation != attempt || !resumed) return@runOnUiThread
                    when {
                        delay == null -> pending = false // No launch after storage failure.
                        delay > 0 -> window.decorView.postDelayed(cooldown, delay)
                        !hasWindowFocus() -> pending = false
                        else -> pending = runCatching {
                            check(lockedAndAwake())
                            startActivity(Intent(this, BookActivity::class.java))
                        }.isSuccess
                    }
                }
            }, "reader-budget").start()
        }
        // Haretic needs a registered power hold action to wake on a short press.
        // Suppress the menu only while locked, leaving the physical wake policy intact.
        runCatching { launch(Kiosk.enter(this, ::launch, allowPowerMenu = false)) }
    }

    private fun reserveLaunch(): Long = synchronized(HomeActivity::class.java) {
        val prefs = getSharedPreferences("recovery", MODE_PRIVATE)
        val now = SystemClock.elapsedRealtime()
        val boot = Settings.Global.getInt(contentResolver, Settings.Global.BOOT_COUNT)
        val start = prefs.getLong("start", -1L)
        val sameBoot = prefs.getInt("boot", -1) == boot
        val count = prefs.getInt("count", 0)
        val delay = RecoveryBudget.retryAfterMs(sameBoot, start, count, now)
        if (delay > 0) return@synchronized delay
        val fresh = !sameBoot || now - start >= RecoveryBudget.WINDOW_MS
        check(prefs.edit().putInt("boot", boot).putLong("start", if (fresh) now else start)
            .putInt("count", if (fresh) 1 else count + 1).commit())
        0L
    }
}

@Suppress("UNUSED_PARAMETER")
object Edition {
    const val requiresLock = true
    fun enter(activity: Activity, verified: (Boolean) -> Unit) =
        verified(runCatching { activity.lockedAndAwake() }.getOrDefault(false))
    fun key(code: Int) = when (code) {
        KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DPAD_LEFT -> Event.WheelPrevious
        KeyEvent.KEYCODE_DPAD_DOWN, KeyEvent.KEYCODE_DPAD_RIGHT -> Event.WheelNext
        else -> null
    }
    fun open(context: Context): PageSource =
        (context.applicationContext as? ReaderLibrary)?.pages() ?: BundledBook.open(context)
    fun fault(e: Exception) = Unit
    fun trace(line: String) = Unit
}

internal typealias ReaderApplication = StockApplication
internal const val ALLOW_SHELL_HISTORY = true
