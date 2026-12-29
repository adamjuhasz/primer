package org.primer.illustrations

import java.io.File
import java.security.MessageDigest
import java.util.Base64

internal fun oldOpening(scene: String) = StoryPage.decode("""{"illustration":"$scene",
    "lines":[{"cue":"natural","text":"Hello, ${character(scene)}!"},{"cue":"playfully","text":"Ready?"}],
    "memory":{"story_so_far":"The adventure begins.","remember":"","in_play":""}}""".toByteArray())

// Resume a pre-update book interrupted immediately before its first draw.
internal fun legacyOpening(root: File) {
    val dir = root.resolve(storyFolder(0)).apply { mkdir() }
    dir.resolve("0-scene").writeText(SEED)
    val notes = oldOpening(SEED).encode()
    val digest = MessageDigest.getInstance("SHA-256")
    digest.update("notes|v2|0|$SEED|".toByteArray())
    dir.resolve("0-story").writeBytes(Base64.getUrlEncoder().withoutPadding().encode(digest.digest(notes)) + notes)
}
