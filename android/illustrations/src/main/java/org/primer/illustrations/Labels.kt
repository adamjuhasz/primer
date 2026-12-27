package org.primer.illustrations

import com.google.gson.JsonArray
import com.google.gson.JsonElement
import com.google.gson.JsonObject

data class Box(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    init { require(left in 0 until right && top in 0 until bottom && right <= 1000 && bottom <= 1000) }
    fun pixels() = listOf(left * 480 / 1000, top * 640 / 1000,
        (right * 480 + 999) / 1000, (bottom * 640 + 999) / 1000)
}

data class Hotspot(val label: String, val box: Box) {
    internal val pixels = box.pixels()
}

/** The same tap can hit a prop and its holder. Prefer the smaller exact hit.
 * Only expand by a few pixels for imprecise taps when nothing was hit directly. */
fun identify(items: List<Hotspot>, x: Float, y: Float): String? {
    if (!x.isFinite() || !y.isFinite() || x < 0 || y < 0 || x >= 480 || y >= 640) return null
    var best: String? = null
    var bestDistance = 10f * 10f
    var bestArea = Int.MAX_VALUE
    for (item in items) {
        val (left, top, right, bottom) = item.pixels
        val area = (right - left) * (bottom - top)
        val dx = maxOf(left - x, x - (right - 1), 0f)
        val dy = maxOf(top - y, y - (bottom - 1), 0f)
        val distance = if (x >= left && x < right && y >= top && y < bottom) 0f else dx * dx + dy * dy
        if (distance < bestDistance || distance == bestDistance && area < bestArea) {
            best = item.label
            bestArea = area
            bestDistance = distance
        }
    }
    return best
}

internal object Labels {
    const val instruction = """objects: array of up to 10 familiar objects visible in the LAST image only, most important first. Use {"label":"moon","box":[left,top,right,bottom]} for each. Use tight boxes with integer coordinates from 0 to 1000 independently on each axis from top left. Use short common English nouns (cup, scarf, moon, reflection, puddle, flower, burrow, star). Exclude Maple the bear, broad backgrounds, text and uncertain objects. Use [] if none."""
    private const val limit = 10
    private val fields = setOf("label", "box")
    private val integer = Regex("[0-9]{1,4}")
    private val words = Regex("[a-zA-Z -]{1,48}")
    private val space = Regex("[ -]+")
    private val modifiers = setOf("a", "an", "the", "small", "little", "tiny", "big", "large", "shining",
        "gold", "golden", "yellow", "red", "coral", "blue", "orange", "purple", "pink", "teal", "green",
        "cream", "white", "brown", "bright", "glowing", "round", "full", "crescent", "cozy",
        "shiny", "bronze", "fluffy", "spiral", "silver", "curling", "sleepy", "soft", "flowering")
    // Only local display strings can reach the reader. Never echo arbitrary model text.
    private val names: Map<String, String> = buildMap {
        fun noun(name: String, vararg aliases: String) {
            put(name.lowercase(), name)
            for (alias in aliases) put(alias, name)
        }
        noun("Cup", "teacup", "tea cup", "mug")
        noun("Scarf", "neck scarf")
        noun("Honey")
        noun("Jar", "honey jar", "honey pot", "honeypot")
        noun("Bee", "bees", "honeybee", "honey bee")
        noun("Hive", "beehive")
        noun("Moon", "moon disc")
        noun("Reflection", "moon reflection", "reflected moon", "moonlight reflection")
        noun("Puddle", "pool", "pool of water")
        noun("Drop", "drops", "water drop", "water drops", "droplet", "droplets", "water droplet",
            "water droplets", "raindrop", "raindrops", "dew drop", "dewdrop")
        noun("Burrow", "rabbit hole", "rabbit burrow", "burrow entrance", "bunny burrow")
        noun("Door", "doorway", "entrance", "burrow door")
        noun("Home", "house", "cottage")
        noun("Star", "stars", "shooting star")
        noun("Cloud", "clouds")
        noun("Sun")
        noun("Rainbow")
        noun("Hill", "hills")
        noun("Path", "trail")
        noun("Pond", "lily pond")
        noun("Stream", "brook")
        noun("River")
        noun("Bridge")
        noun("Rock", "stone", "pebble")
        noun("Flower", "flowers", "blossom", "bloom", "daisy", "daisies", "tulip", "tulips", "bluebell", "water lily")
        noun("Leaf", "leaves", "lily pad", "lily pads")
        noun("Tree", "trees", "pear tree")
        noun("Log", "mossy log")
        noun("Moss")
        noun("Fern", "ferns")
        noun("Meadow")
        noun("Garden")
        noun("Bush", "bushes")
        noun("Grass")
        noun("Mushroom", "mushrooms", "toadstool")
        noun("Acorn", "acorns")
        noun("Boat", "leaf boat")
        noun("Bell", "bluebell bell")
        noun("Feather")
        noun("Lantern", "pear lantern")
        noun("Shell", "seashell", "sea shell")
        noun("Kite", "butterfly kite")
        noun("Seed", "seeds", "dandelion seed")
        noun("Bird", "birds")
        noun("Butterfly", "butterflies")
        noun("Firefly", "fireflies")
        noun("Snail")
        noun("Owl")
        noun("Frog")
        noun("Fish")
    }

    private fun label(value: JsonElement): String? {
        if (!value.isJsonPrimitive || !value.asJsonPrimitive.isString) return null
        val raw = value.asString
        if (!words.matches(raw)) return null
        val key = raw.trim().lowercase().split(space).dropWhile { it in modifiers }.joinToString(" ")
        return names[key]
    }

    private fun parseItem(value: JsonElement): Hotspot? {
        if (!value.isJsonObject || value.asJsonObject.keySet() != fields) return null
        val obj = value.asJsonObject
        val name = label(obj["label"]) ?: return null
        val coords = obj["box"].takeIf { it.isJsonArray }?.asJsonArray ?: return null
        if (coords.size() != 4) return null
        val (l, t, r, b) = coords.map {
            if (!it.isJsonPrimitive || !it.asJsonPrimitive.isNumber || !integer.matches(it.asString)) return null
            it.asInt
        }
        // Discard specks and huge regions that would swallow ordinary background taps.
        if (r > 1000 || b > 1000 || r - l < 6 || b - t < 6 || (r - l) * (b - t) > 600_000) return null
        return Hotspot(name, Box(l, t, r, b))
    }

    fun parse(value: JsonElement): List<Hotspot> {
        if (!value.isJsonArray) return emptyList()
        return value.asJsonArray.asSequence().take(limit).mapNotNull(::parseItem).distinct().toList()
    }

    fun encode(items: List<Hotspot>): String = JsonArray().apply {
        for ((name, box) in items.take(limit)) {
            require(names[name.lowercase()] == name)
            add(JsonObject().apply {
                addProperty("label", name)
                add("box", JsonArray().apply { add(box.left); add(box.top); add(box.right); add(box.bottom) })
            })
        }
    }.toString()
}
