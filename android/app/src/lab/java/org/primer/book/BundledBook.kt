package org.primer.book

import android.content.Context
import primer.content.Book
import primer.content.PackVerifier
import java.io.File

// TEST only. Verify the packaged fixture on every cold start, with no import path.
internal object BundledBook {

    fun open(context: Context): Book {
        val key = context.assets.open("TEST.der").use { it.readBytes() }
        val verifier = PackVerifier(mapOf("test-v1" to key)) { data ->
            val probe = bitmap(data)
            probe?.recycle()
            probe != null
        }
        val file = File(context.filesDir, "demo.primer")
        context.assets.open("demo.primer").use { input ->
            file.outputStream().use { output -> input.copyTo(output) }
        }
        return verifier.verify(file)
    }
}
