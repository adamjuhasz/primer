package org.primer.lightlab

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.ImageFormat
import android.hardware.camera2.*
import android.hardware.camera2.params.OutputConfiguration
import android.hardware.camera2.params.SessionConfiguration
import android.media.ImageReader
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Size
import java.io.File

/** Every callback and close runs on the main looper. One lifetime per contiguous metering interval. */
internal class Meter(private val context: Context, private val allowed: () -> Boolean,
                     private val fail: (String) -> Unit,
                     private val event: ((String) -> Unit)? = null,
                     private val light: ((Double) -> Unit)? = null) {
    private val handler = Handler(Looper.getMainLooper())
    private val manager = checkNotNull(context.getSystemService(CameraManager::class.java))
    private var device: CameraDevice? = null
    private var session: CameraCaptureSession? = null
    private var reader: ImageReader? = null
    private var closed = false
    private val pairs = ScalarPairs(SystemClock.elapsedRealtime())

    private fun sendPair() {
        if (light != null) pairs.take(SystemClock.elapsedRealtime())?.let(light)
    }

    fun take(now: Long, checkingUsb: Boolean): Double? {
        check(!closed)
        return pairs.take(now, checkingUsb)
    }

    fun checkTarget(): String {
        val id = manager.cameraIdList.single()
        val info = manager.getCameraCharacteristics(id)
        check(markerMatches(Build.VERSION.INCREMENTAL, BuildConfig.INCREMENTAL,
            info[CameraCharacteristics.INFO_VERSION], BuildConfig.HAL_DIGEST,
            File("/vendor/etc/libcamera/camera_hal.yaml")))
        check(info[CameraCharacteristics.LENS_FACING] == CameraCharacteristics.LENS_FACING_BACK)
        val streams = checkNotNull(info[CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP])
        check(Size(320, 240) in streams.getOutputSizes(ImageFormat.YUV_420_888))
        return id
    }

    @SuppressLint("MissingPermission") // allowed() checks CAMERA and its AppOp before use.
    fun open() {
        check(!closed && reader == null && allowed())
        val id = checkTarget()
        val stream = ImageReader.newInstance(320, 240, ImageFormat.YUV_420_888, 2)
        reader = stream
        stream.setOnImageAvailableListener({ source ->
            if (closed) return@setOnImageAvailableListener
            try {
                source.acquireLatestImage()?.use { frame ->
                    check(frame.format == ImageFormat.YUV_420_888 && frame.width == 320 && frame.height == 240)
                    val planes = frame.planes
                    check(planes.size == 3)
                    val y = planes[0].buffer.get(planes[0].buffer.position()).toInt() and 255
                    check(y in 16..235)
                    for (i in 0..2) {
                        val plane = planes[i]
                        val scale = if (i == 0) 1 else 2
                        uniform(plane.buffer, 320 / scale, 240 / scale, plane.rowStride, plane.pixelStride,
                            if (i == 0) y else 128)
                    }
                    pairs.frame(SystemClock.elapsedRealtime(), frame.timestamp, y)
                    sendPair()
                }
            } catch (_: Exception) { fail("Invalid scalar output") }
        }, handler)
        check(allowed())
        manager.openCamera(id, object : CameraDevice.StateCallback() {
            override fun onOpened(camera: CameraDevice) {
                if (closed) return camera.close()
                device = camera
                try {
                    event?.invoke("opened")
                    check(allowed())
                    val output = OutputConfiguration(stream.surface).apply {
                        if (Build.VERSION.SDK_INT >= 33) timestampBase = OutputConfiguration.TIMESTAMP_BASE_SENSOR
                    }
                    val config = SessionConfiguration(SessionConfiguration.SESSION_REGULAR,
                        listOf(output), context.mainExecutor,
                        object : CameraCaptureSession.StateCallback() {
                            override fun onConfigured(active: CameraCaptureSession) {
                                if (closed) return active.close()
                                session = active
                                try {
                                    check(allowed())
                                    val request = camera.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW).apply {
                                        addTarget(stream.surface)
                                        set(CaptureRequest.CONTROL_AE_MODE, CaptureRequest.CONTROL_AE_MODE_ON)
                                        set(CaptureRequest.FLASH_MODE, CaptureRequest.FLASH_MODE_OFF)
                                    }.build()
                                    active.setRepeatingRequest(request, capture, handler)
                                } catch (_: Exception) { fail("Capture unavailable") }
                            }
                            override fun onConfigureFailed(active: CameraCaptureSession) {
                                if (!closed) fail("Configuration failed")
                            }
                        })
                    camera.createCaptureSession(config)
                } catch (_: Exception) { fail("Camera unavailable") }
            }
            override fun onError(camera: CameraDevice, error: Int) = disconnect(camera)
            override fun onClosed(camera: CameraDevice) {
                if (closed) event?.invoke("closed") else fail("Unexpected camera close")
            }
            override fun onDisconnected(camera: CameraDevice) = disconnect(camera)
            private fun disconnect(camera: CameraDevice) {
                camera.close()
                if (!closed) fail("Camera disconnected")
            }
        }, handler)
    }

    private val capture = object : CameraCaptureSession.CaptureCallback() {
        override fun onCaptureCompleted(session: CameraCaptureSession, request: CaptureRequest,
                                        result: TotalCaptureResult) {
            if (closed) return
            try {
                result[CaptureResult.SENSOR_TEST_PATTERN_MODE]?.let {
                    check(it == CaptureResult.SENSOR_TEST_PATTERN_MODE_OFF)
                }
                pairs.metadata(SystemClock.elapsedRealtime(), result[CaptureResult.SENSOR_TIMESTAMP],
                    result[CaptureResult.SENSOR_SENSITIVITY], result[CaptureResult.SENSOR_EXPOSURE_TIME])
                sendPair()
            } catch (_: Exception) { fail("Invalid exposure data") }
        }

        override fun onCaptureFailed(session: CameraCaptureSession, request: CaptureRequest, failure: CaptureFailure) {
            if (!closed) fail("Capture stopped")
        }
    }

    fun close() {
        closed = true
        runCatching { session?.close() }
        runCatching { device?.close() }
        runCatching { reader?.close() }
    }
}
