package org.primer.book

import android.app.Activity
import org.primer.illustrations.AdultActivity
import org.primer.illustrations.readApprovedBook
import primer.content.PageSource

/** One APK and one reader. Only an explicit, privileged adult session can edit the cache. */
class ConnectedApplication : StockApplication(), ReaderLibrary {
    private var reviewed = false

    override fun onActivityResumed(activity: Activity) {
        super.onActivityResumed(activity)
        // Both activities live in :reader. Re-open on return from the editor,
        // without polling the filesystem or reloading on an ordinary wake.
        when (activity) {
            is AdultActivity -> reviewed = true
            is BookActivity -> if (reviewed) {
                reviewed = false
                activity.reloadAfterReview()
            }
        }
    }

    override fun approved(): PageSource? {
        val book = readApprovedBook(noBackupFilesDir) ?: return null
        return object : PageSource {
            override val packId = "pip-" + book.digest
            override val revision = 1
            override val pageCount = book.pages.size
            override fun page(index: Int) = book.pages[index].copyOf()
        }
    }
}
