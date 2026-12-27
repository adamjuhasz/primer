package org.primer.illustrations

import android.app.Activity
import android.app.ActivityManager
import android.app.KeyguardManager
import android.app.admin.DevicePolicyManager
import android.content.pm.ApplicationInfo
import android.os.PowerManager
import android.os.UserManager
import android.view.WindowInsetsController
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Typeface
import android.os.Bundle
import android.os.SystemClock
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.view.WindowManager
import android.widget.Button
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import java.util.concurrent.Executors

private val worker = Executors.newSingleThreadExecutor()

internal fun Page.decode(): Bitmap {
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(data, 0, data.size, bounds)
    require(bounds.outMimeType == "image/jpeg" && bounds.outWidth == 480 && bounds.outHeight == 640)
    return requireNotNull(BitmapFactory.decodeByteArray(data, 0, data.size))
}

class AdultActivity : Activity() {
    private val book by lazy { Book(noBackupFilesDir) }
    private val vault by lazy { Vault(noBackupFilesDir) }
    private lateinit var column: LinearLayout
    private var page = 0
    private var epoch = 0
    private val close = Runnable { finish() }

    private fun allowed(): Boolean {
        val policy = getSystemService(DevicePolicyManager::class.java)
        return packageName == "org.primer.book" &&
            applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE == 0 &&
            getSystemService(PowerManager::class.java).isInteractive &&
            getSystemService(UserManager::class.java).isUserUnlocked &&
            !getSystemService(KeyguardManager::class.java).isKeyguardLocked &&
            policy.isDeviceOwnerApp(packageName) && policy.isLockTaskPermitted(packageName) &&
            getSystemService(ActivityManager::class.java).lockTaskModeState == ActivityManager.LOCK_TASK_MODE_LOCKED
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        if (state != null || intent.action != "org.primer.book.ILLUSTRATE" ||
            intent.component != componentName || intent.data != null || intent.clipData != null ||
            intent.type != null || intent.categories != null || !intent.extras?.keySet().isNullOrEmpty() ||
            !allowed()) {
            finish()
            return
        }
        window.decorView.windowInsetsController?.apply {
            systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            hide(WindowInsets.Type.systemBars())
        }
        onUserInteraction()
        editor()
    }

    override fun onUserInteraction() {
        super.onUserInteraction()
        window.decorView.removeCallbacks(close)
        window.decorView.postDelayed(close, 90_000)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        finish()
    }

    override fun onPause() {
        epoch++
        window.decorView.removeCallbacks(close)
        finish()
        super.onPause()
    }

    private fun reset() {
        column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            val pad = (resources.displayMetrics.density * 16).toInt()
            setPadding(pad, pad, pad, pad)
        }
        setContentView(ScrollView(this).apply {
            setBackgroundColor(Color.rgb(255, 249, 235))
            addView(column)
        })
    }

    private fun label(value: String, size: Float = 16f) {
        column.addView(TextView(this).apply {
            text = value
            textSize = size
            gravity = Gravity.CENTER
            setPadding(0, 12, 0, 12)
            if (size >= 22) typeface = Typeface.SERIF
            setTextColor(Color.rgb(27, 55, 70))
        })
    }

    private fun action(name: String, run: () -> Unit) {
        column.addView(Button(this).apply {
            text = name
            isAllCaps = false
            filterTouchesWhenObscured = true
            setOnClickListener { if (!isFinishing && allowed()) run() else finish() }
        }, -1, -2)
    }

    private fun picture(bitmap: Bitmap) {
        column.addView(ImageView(this).apply {
            setImageBitmap(bitmap)
            adjustViewBounds = true
            maxHeight = (resources.displayMetrics.heightPixels * 0.62).toInt()
            contentDescription = story[page].scene
        }, -1, -2)
    }

    private fun <T> work(job: () -> T, done: (T) -> Unit) {
        val ticket = ++epoch
        reset()
        label("One moment…")
        worker.execute {
            val result = runCatching(job)
            runOnUiThread {
                if (ticket != epoch || isDestroyed || isFinishing) return@runOnUiThread
                reset()
                result.onSuccess(done).onFailure {
                    label("Unable to finish. Check storage and connection. Check OpenRouter activity before another paid request.")
                    action("Return to book") { finish() }
                }
            }
        }
    }

    private data class State(
        val draft: String?, val image: Bitmap?, val ready: Boolean,
        val key: Boolean, val pending: Boolean, val last: String?
    )

    private fun editor(message: String = "") {
        val index = page
        work({
            val draft = book.read(index, true)
            State(draft?.id, (draft ?: book.read(index))?.decode(), book.ready(),
                vault.saved(), book.pending(), book.entries().lastOrNull())
        }) { state ->
            label("PRIMER   •   ADULTS ONLY", 13f)
            label(TITLE, 26f)
            if (message.isNotEmpty()) label(message)
            if (state.ready) label("All six pages approved.")
            action("Return to book") { finish() }
            label("Page ${index+1} of ${story.size}   ·   " + when {
                state.draft != null -> "Draft"
                state.image != null -> "Approved"
                else -> "Empty"
            })
            state.image?.let { picture(it) }
            label(story[index].verse, 22f)
            if (state.draft != null) {
                label("Review the final crop and words. Reject unsafe imagery, errors, lettering or brands.")
                action("Approve this page") {
                    work({ book.approve(index, state.draft) }) {
                        if (page < story.lastIndex) page++
                        editor()
                    }
                }
                action("Reject draft") { work({ book.reject(index) }) { editor() } }
            } else {
                action("Draw local draft • free") { work({ book.stage(index, illustrate(index)) }) { editor() } }
            }
            if (index > 0) action("Previous page") { page--; editor() }
            if (index < story.lastIndex) action("Next page") { page++; editor() }
            label("OpenRouter   ·   Recraft V4", 22f)
            if (state.pending) {
                label("Possible charge. Check your OpenRouter activity before continuing.")
                action("I checked the charge") { work({ book.reconcile() }) { editor() } }
            } else if (state.key && state.draft == null) {
                action("Get a quote for this page") { work({ Router().quote() }) { offer(index, it) } }
            }
            if (state.key) action("Forget key") {
                work({ vault.forget() }) { editor() }
            } else {
                action("Check storage and price • free") {
                    work({ vault.checkStorage() }) {
                        work({ priceStatus() }) { detail -> editor("Key storage verified. $detail") }
                    }
                }
                action("Add OpenRouter key") { enterKey() }
            }
            state.last?.let { label("Last request (epoch ms, page, quote in µUSD, billed USD or status)\n$it", 13f) }
        }
    }

    // Stay inside Primer. No OS keyboard, clipboard, autofill, saved state or intent extras.
    private fun enterKey() {
        reset()
        val digits = StringBuilder(64)
        label("OpenRouter • spend-limited key")
        label("Enter the 64 digits after sk-or-v1-")
        val counter = TextView(this).apply {
            gravity = Gravity.CENTER
            textSize = 18f
            text = getString(R.string.illustration_key_progress, 0)
        }
        column.addView(counter)
        fun update() { counter.text = getString(R.string.illustration_key_progress, digits.length) }
        for (row in "0123456789abcdef".chunked(4)) {
            val keys = LinearLayout(this)
            for (character in row) {
                keys.addView(Button(this).apply {
                    text = character.toString()
                    isAllCaps = false
                    setPadding(0, 0, 0, 0)
                    filterTouchesWhenObscured = true
                    setOnClickListener {
                        if (digits.length < 64) digits.append(character)
                        update()
                    }
                }, LinearLayout.LayoutParams(0, -2, 1f))
            }
            column.addView(keys, -1, -2)
        }
        action("Delete last") { if (digits.isNotEmpty()) digits.deleteAt(digits.lastIndex); update() }
        action("Save key on this R1") {
            if (digits.length == 64) {
                val value = "sk-or-v1-$digits"
                digits.clear()
                work({ vault.save(value) }) { editor() }
            } else counter.text = getString(R.string.illustration_key_remaining, 64 - digits.length)
        }
        action("Cancel") { digits.clear(); editor() }
    }

    // Display only controlled diagnostics. Provider payloads and exception text are private.
    private fun priceStatus(): String = try {
        val usd = Router().quote().toBigDecimal().movePointLeft(6).toPlainString()
        "Recraft V4 • USD $usd per image"
    } catch (e: Exception) {
        when (e) {
            is CatalogUnavailable -> "Price unavailable (HTTP ${e.status})."
            is java.net.UnknownHostException -> "Cannot resolve OpenRouter. Check Wi-Fi or DNS."
            is javax.net.ssl.SSLException -> "Secure connection failed. Check the clock and network."
            is java.net.SocketTimeoutException -> "Price request timed out."
            is java.net.SocketException -> "Connection failed. Check Wi-Fi."
            is SecurityException -> "Network access denied by Android."
            is java.io.IOException -> "Price request interrupted."
            else -> "Could not verify the model or price within the spending limit."
        }
    }

    private fun offer(index: Int, quote: Int) {
        val expiry = SystemClock.elapsedRealtime() + 60_000
        val dollars = quote.toBigDecimal().movePointLeft(6).toPlainString()
        label("One image • estimated USD $dollars", 22f)
        label("OpenRouter → Recraft V4. Actual charges may differ. Set a provider-side spending limit.")
        label(story[index].prompt)
        action("I’m an adult • generate one paid image") {
            if (!allowed()) finish() else {
                work({
                    check(SystemClock.elapsedRealtime() < expiry && Router().quote() == quote)
                    val key = vault.load()
                    book.generate(index, quote) { Router().generate(key, it, ::normalize) }
                }) { editor() }
            }
        }
        action("Cancel") { editor() }
    }
}
