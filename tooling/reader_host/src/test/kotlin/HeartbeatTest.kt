package org.primer.book

import android.content.Context
import android.content.Intent
import android.os.Binder
import android.os.IBinder
import android.os.Looper
import android.os.Parcel
import android.os.Process
import com.google.gson.JsonParser
import java.io.File
import java.time.Duration
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.LooperMode
import org.robolectric.shadows.ShadowBinder

private var locked = true
private var lockChecks = 0
internal fun Context.lockedAndAwake(): Boolean {
    lockChecks++
    return locked
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], manifest = Config.NONE)
@LooperMode(LooperMode.Mode.PAUSED)
class HeartbeatTest {
    private val timing = File(checkNotNull(System.getProperty("reader.contract"))).reader().use {
        JsonParser.parseReader(it).asJsonObject.getAsJsonObject("watchdogMs")
    }
    private val timeout = timing["timeout"].asLong
    private val grace = timing["grace"].asLong
    private val loop get() = shadowOf(Looper.getMainLooper())
    private val intent = Intent()
    private lateinit var service: HeartbeatService
    private lateinit var connection: IBinder

    private class Token : Binder() {
        var expired = 0
        override fun onTransact(code: Int, data: Parcel, reply: Parcel?, flags: Int): Boolean {
            assertEquals(IBinder.FIRST_CALL_TRANSACTION + 1, code)
            assertEquals(IBinder.FLAG_ONEWAY, flags)
            expired++
            return true
        }
    }

    @Before fun setup() {
        locked = true
        lockChecks = 0
        ShadowBinder.setCallingUid(Process.myUid())
        ShadowBinder.setCallingPid(Process.myPid() + 1)
        service = Robolectric.buildService(HeartbeatService::class.java).create().get()
        connection = service.onBind(intent)
    }

    @After fun teardown() {
        service.onDestroy()
        ShadowBinder.reset()
    }

    private fun pulse(token: Token?, endpoint: IBinder = connection): Boolean {
        val data = Parcel.obtain()
        return try {
            data.writeStrongBinder(token)
            endpoint.transact(IBinder.FIRST_CALL_TRANSACTION, data, null, IBinder.FLAG_ONEWAY)
        } finally {
            data.recycle()
        }
    }

    private fun advance(ms: Long) = loop.idleFor(Duration.ofMillis(ms))

    @Test fun pulseRestartsDeadlineAndCancelsEscalation() {
        val token = Token()
        assertTrue(pulse(token))
        advance(timeout - 1)
        assertTrue(pulse(token))
        advance(timeout - 1)
        assertEquals(0, token.expired)
        advance(1)
        assertEquals(1, token.expired)
        assertTrue(pulse(token))
        advance(grace)
        assertEquals(1, token.expired)
        assertEquals(1, lockChecks)
        advance(timeout - grace)
        assertEquals(2, token.expired)
    }

    @Test fun rejectsMissingTokenWrongUidAndHomeProcess() {
        val token = Token()
        assertFalse(pulse(null))
        ShadowBinder.setCallingUid(Process.myUid() + 1)
        assertFalse(pulse(token))
        ShadowBinder.setCallingUid(Process.myUid())
        ShadowBinder.setCallingPid(Process.myPid())
        assertFalse(pulse(token))
        advance(timeout)
        assertEquals(0, token.expired)
    }

    @Test fun unbindInvalidatesQueuedPulsesAndOldConnection() {
        val old = Token()
        val stale = connection
        assertTrue(pulse(old))
        loop.idle()
        assertTrue(pulse(old))
        service.onUnbind(intent)
        connection = service.onBind(intent)
        val fresh = Token()
        assertTrue(pulse(fresh))
        assertTrue(pulse(old, stale))
        advance(timeout)
        assertEquals(0, old.expired)
        assertEquals(1, fresh.expired)
        service.onUnbind(intent)
        advance(timeout + grace)
        assertEquals(1, fresh.expired)
        assertEquals(1, lockChecks)
    }

    @Test fun sleepDisarmsUntilScreenOnStartsFreshDeadline() {
        val token = Token()
        assertTrue(pulse(token))
        advance(timeout - 1)
        service.sendBroadcast(Intent(Intent.ACTION_SCREEN_OFF))
        advance(timeout + grace)
        assertEquals(0, token.expired)
        service.sendBroadcast(Intent(Intent.ACTION_SCREEN_ON))
        advance(timeout - 1)
        assertEquals(0, token.expired)
        advance(1)
        assertEquals(1, token.expired)
    }

    @Test fun inactiveReaderDoesNotReceiveExpiry() {
        val token = Token()
        assertTrue(pulse(token))
        locked = false
        advance(timeout + grace)
        assertEquals(0, token.expired)
    }

    @Test fun escalationRechecksLockOnlyAfterGraceAndSkipsInactiveReader() {
        val token = Token()
        assertTrue(pulse(token))
        advance(timeout)
        assertEquals(1, token.expired)
        locked = false
        advance(grace - 1)
        assertEquals(1, lockChecks)
        advance(1)
        assertEquals(2, lockChecks)
    }
}
