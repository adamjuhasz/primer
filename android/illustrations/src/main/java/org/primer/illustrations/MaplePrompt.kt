package org.primer.illustrations

internal const val SEED = "discovering a tiny golden star beneath a curling fern"
internal const val MOSS_SEED = "Moss discovers a floating blue bubble in a sunlit meadow"
internal fun character(scene: String) = if (Regex("""\bMoss\b""").containsMatchIn(scene)) "Moss" else "Maple"

internal fun continuationPrompt(scene: String): String {
    require(NextScene.isGenerated(scene))
    val hero = character(scene)
    return "New picture book page. Show this action clearly: $scene. " +
        "Use the reference for $hero's character design and cut-paper texture only. " +
        "Rebuild the entire background, pose and camera angle for this event. " +
        "Show one large readable action, a clear silhouette and a simple setting. No lettering or borders."
}

internal fun maplePrompt(scene: String): String {
    require(NextScene.isGenerated(scene))
    if (character(scene) == "Moss") return "Original tactile cut-paper picture book, portrait 3:4. " +
        "Moss is a friendly teal dinosaur with sunny yellow back plates and a cream belly. $scene. " +
        "Layered paper texture, soft luminous colors. Show the whole dinosaur and action. No text or logos."
    val beat = if ("Maple" in scene) scene else "Maple is $scene"
    return "Original tactile cut-paper picture book, portrait 3:4. One small honey brown bear cub named Maple with round ears, a cream muzzle, black oval eyes and a red scarf. $beat. " +
        "Soft luminous colors, delicate paper texture, gentle and uncluttered. Show the whole friendly cub and the main object clearly. No text, logos or borders."
}

// Never concatenate provider prose into the next generation prompt.
enum class Refinement(val suffix: String) {
    BEAR(" Show one small honey brown bear cub with round ears, a cream muzzle and red scarf. Keep the same layered paper silhouette."),
    FRAME(" Leave space around the whole bear, both ears, feet and scarf, with the action clearly inside the middle of the page."),
    SCENE(" Make the described action unmistakable. Give its main object a clear silhouette.")
}

// Only for opening previously published pages. Never reintroduce a withheld legacy picture.
internal fun legacyAccepted(json: String): Boolean {
    val obj = json.toByteArray().json()
    val fields = setOf("safe", "consistent", "scene", "framed")
    require(obj.keySet() == fields || obj.keySet() == fields + setOf("bear", "objects"))
    require(fields.all { obj[it].asJsonPrimitive.isBoolean })
    return obj["safe"].asBoolean
}

internal const val WRITER_MODEL = "deepseek/deepseek-v4.1-flash-1214"
internal const val WRITER_REQUEST_MODEL = "$WRITER_MODEL:exacto"
