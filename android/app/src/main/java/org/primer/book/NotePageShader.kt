package org.primer.book

import android.annotation.TargetApi
import android.graphics.Bitmap
import android.graphics.BitmapShader
import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.RuntimeShader
import android.graphics.Shader
import kotlin.math.sin

/**
 * Inverse of NotePage's forward mesh. Each pixel sits on one line parallel
 * to the pull. Trace that line to the nearest face, then sample its ink.
 * The same pose drives the software fallback and these shader uniforms.
 */
@TargetApi(33)
internal class NotePageShader {
    private val effect = RuntimeShader(SOURCE)
    private val paint = Paint().apply { shader = effect }
    private var leaf: Bitmap? = null
    private var below: Bitmap? = null
    private val empty = LinearGradient(0f, 0f, 1f, 1f, 0, 0, Shader.TileMode.CLAMP)

    private fun texture(image: Bitmap) =
        BitmapShader(image, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP).apply {
            filterMode = BitmapShader.FILTER_MODE_LINEAR
        }

    fun release() {
        if (leaf == null && below == null) return
        effect.setInputShader("sheet", empty)
        effect.setInputShader("under", empty)
        leaf = null
        below = null
    }

    fun draw(canvas: Canvas, front: Bitmap, next: Bitmap, bounds: RectF, pose: NotePage) {
        if (leaf !== front || below !== next) {
            effect.setInputShader("sheet", texture(front))
            effect.setInputShader("under", texture(next))
            effect.setFloatUniform("scale", front.width / 480f, front.height / 640f,
                next.width / 480f, next.height / 640f)
            leaf = front
            below = next
        }
        val radius = NotePage.RADIUS
        effect.setFloatUniform("axis", pose.nx, pose.ny, 1f / pose.nx, 1f / pose.ny)
        effect.setFloatUniform("pose", pose.hinge, pose.edge, pose.shortening, pose.lift)
        effect.setFloatUniform("roll", pose.tangent - radius * pose.tilt,
            pose.edge - radius * (1f - sin(pose.tilt)), radius, NotePage.BEND)
        canvas.drawRect(bounds, paint)
    }

    private companion object {
        const val SOURCE = """
            uniform shader sheet;
            uniform shader under;
            uniform float4 scale;
            uniform float4 axis;
            uniform float4 pose;
            uniform float4 roll;

            half4 main(float2 p) {
                float q = dot(p, axis.xy);
                float rim = pose.y - q;
                float radius = roll.z;
                float bend = roll.w;
                float shadow = pose.w * clamp(pose.y / 74.0, 0.0, 1.0);
                if (rim < -74.0 || pose.y <= 0.0) return under.eval(p * scale.zw);

                // Distance to the two free edges along this slice of the page.
                float2 free = (float2(480.0, 640.0) - p) * axis.zw;
                float limit = min(free.x, free.y);
                float arc = rim < radius ? radius * asin(clamp(1.0 - rim / radius, 0.0, 1.0)) : 0.0;
                float back = roll.x + 3.14159265 * radius + max(0.0, rim - radius) - arc - q;
                float margin = limit - back;
                if (q <= pose.x && margin < -36.0) return sheet.eval(p * scale.xy);

                // Only the silhouette needs two samples. Blend across a subpixel
                // edge to keep the diagonal tip from crawling between frames.
                float reverse = smoothstep(-1.2, 1.2, margin);
                half3 paper = half3(0.0);
                if (rim > -0.65 && reverse > 0.0) {
                    // Transmitted ink on the reverse. The outer rim catches a thin
                    // highlight, with a broad, soft falloff around the roll.
                    half3 ink = sheet.eval((p + back * axis.xy) * scale.xy).rgb;
                    paper = mix(ink, half3(1.0, 0.957, 0.865), 0.61);
                    float band = clamp(rim / radius, 0.0, 1.0);
                    float shine = 1.0 - abs(band - 0.28) * 2.6;
                    paper += half3(0.085) * max(0.0, shine);
                    paper *= 1.0 - 0.16 * (1.0 - smoothstep(0.0, 0.22, band));
                    paper += half3(0.11) * (1.0 - smoothstep(0.0, 2.2, margin));
                    if (rim >= 0.65 && reverse == 1.0) return half4(paper, 1.0);
                }

                // Invert the rounded bend, tilted span or cylindrical roll.
                float d = q - pose.x;
                float front = 0.0;
                if (q > roll.y) {
                    front = roll.x + arc - q;
                } else if (d > 0.0) {
                    float k = pose.z;
                    if (d < bend * (1.0 - 0.5 * k)) {
                        front = 2.0 * d / (1.0 + sqrt(max(0.0, 1.0 - 2.0 * k * d / bend))) - d;
                    } else {
                        front = (d - 0.5 * bend) * k / (1.0 - k);
                    }
                }
                float coverage = smoothstep(-0.65, 0.65, min(rim, limit - front));
                half4 face = half4(0.0);
                if (coverage > 0.0) {
                    face = sheet.eval((p + front * axis.xy) * scale.xy);
                    // Shadow from the lifted tip falls across the front below it.
                    float contact = (1.0 - smoothstep(0.0, 36.0, -margin)) * pose.w;
                    face.rgb *= 1.0 - contact * 0.22;
                    face.rgb = mix(face.rgb, paper, reverse);
                    if (coverage == 1.0) return face;
                }
                half4 base = under.eval(p * scale.zw);
                float falloff = clamp(1.0 - max(-rim, front - limit) / 74.0, 0.0, 1.0);
                base.rgb *= 1.0 - shadow * 0.42 * falloff * falloff;
                return mix(base, face, coverage);
            }
        """
    }
}
