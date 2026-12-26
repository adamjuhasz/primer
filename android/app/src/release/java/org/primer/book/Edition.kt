@file:Suppress("UNUSED_PARAMETER")
package org.primer.book

import android.app.Activity
import android.content.Context
import primer.Event
import primer.content.Book

// No owner trust root, reviewed art or delivery channel yet. Fail closed.
object Edition {
    fun enter(activity: Activity) = Unit
    fun key(code: Int): Event? = null
    fun open(context: Context): Book? = null
    fun fault(e: Exception) = Unit
    fun trace(line: String) = Unit
}
