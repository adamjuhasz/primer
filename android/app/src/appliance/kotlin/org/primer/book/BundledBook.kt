package org.primer.book

import android.content.Context
import primer.content.Book

// No approved artwork or owner trust root has been supplied.
internal object BundledBook {
    fun open(context: Context): Book? = null
}
