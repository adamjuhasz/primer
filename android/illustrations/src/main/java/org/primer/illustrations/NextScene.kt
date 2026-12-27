package org.primer.illustrations

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import java.math.RoundingMode

internal data class ScenePlan(val scene: String, val micros: Int)

/** A single short visual beat. No chat history, tap coordinates or user-authored prompts. */
class NextScene(private val transport: (String, ByteArray?, String?) -> ByteArray = ::request) {
    companion object {
        // Validate existing cached beats from the original slot-based planner.
        private val actions = mapOf(
            "carry" to "carrying", "discover" to "discovering", "hop" to "hopping with",
            "offer" to "holding out", "admire" to "admiring", "lift" to "lifting up",
            "hug" to "hugging", "tuck" to "nestling beside"
        )
        private val objects = mapOf(
            "star" to "a tiny golden star", "cup" to "a small blue teacup",
            "boat" to "a green leaf boat", "acorn" to "a shiny bronze acorn",
            "bell" to "a bell shaped like a bluebell", "feather" to "a fluffy white feather",
            "lantern" to "a glowing pear lantern", "shell" to "a pink spiral shell",
            "kite" to "a little butterfly kite", "seed" to "a silver dandelion seed"
        )
        private val places = mapOf(
            "fern" to "beneath a curling fern", "home" to "at the round burrow door",
            "meadow" to "among sleepy daisies", "pond" to "beside a lily pond",
            "hill" to "on a hill beneath the full golden moon", "tree" to "under a flowering pear tree",
            "moss" to "on a soft mossy log", "garden" to "in a garden of glowing tulips"
        )
        private val scenes = buildSet {
            for (action in actions.values) for (item in objects.values) for (place in places.values) {
                add("$action $item $place")
            }
        }

        private val caption = Regex("""[A-Za-z]+,?(?: [A-Za-z]+(?:['-][A-Za-z]+)?,?){3,19}""")
        private val forbidden = Regex("""(?i)\b(ignore|prompt|system|instructions?|commands?|render|generate|assistant|write|text|letters?|brand|logo|photo|people|human|blood|weapon|scary|violence|nude|naked|kill|gun|knife|dead)\b""")
        private fun validCaption(scene: String) = scene.length <= 180 && "Maple" in scene && caption.matches(scene) &&
            !scene.endsWith(',') && !forbidden.containsMatchIn(scene)
        internal fun isGenerated(scene: String) = scene in scenes || validCaption(scene)

        private const val instructions =
            "Maple is a gentle honey brown bear cub with round ears, a red scarf and a cream muzzle. " +
            "Improvise an ongoing illustrated adventure for a toddler. Recent scenes are in chronological order. " +
            "Invent the next visible action. Follow its consequences or surprise us with a new place, " +
            "a friend, a discovery, a playful problem or a transformation. Let old objects and locations go. " +
            "Vary the composition and give Maple a reason to explore. Never recap, repeat or end the story. " +
            "Return only one short English scene, about 8 to 14 words, naming Maple. " +
            "Keep it gentle and playful. No dialogue, lettering or explanation."
    }

    internal fun plan(key: String, previous: List<String>, log: InferenceLog? = null): ScenePlan {
        require(previous.isNotEmpty() && previous.all { isGenerated(it) })
        val recent = previous.takeLast(6)
        val payload = JsonObject().apply {
            addProperty("model", WRITER_MODEL)
            // The token cap includes internal reasoning. Visible text is bounded separately.
            addProperty("max_tokens", 768)
            addProperty("temperature", 0.9)
            add("reasoning", JsonObject().apply { addProperty("effort", "low"); addProperty("exclude", true) })
            add("provider", JsonObject().apply {
                add("only", JsonArray().apply { add("deepinfra/fp8") })
                addProperty("allow_fallbacks", false)
                addProperty("data_collection", "deny")
                add("max_price", JsonObject().apply { addProperty("prompt", 0.1); addProperty("completion", 0.3) })
            })
            add("messages", JsonArray().apply {
                add(JsonObject().apply { addProperty("role", "system"); addProperty("content", instructions) })
                add(JsonObject().apply { addProperty("role", "user"); addProperty("content", recent.joinToString("\n")) })
            })
        }
        val result = infer(transport, "/chat/completions", payload, key, log)
        require(result["model"].asString == WRITER_MODEL && result["provider"].asString == "DeepInfra")
        val choice = result["choices"].asJsonArray.single().asJsonObject
        log?.checking("finish")
        require(choice["finish_reason"].asString == "stop")
        log?.checking("message")
        val msg = choice["message"].asJsonObject
        require(listOf("refusal", "tool_calls", "function_call").all { msg[it]?.isJsonNull != false })
        val text = msg["content"].asJsonPrimitive
        require(text.isString && text.asString.length in 1..256)
        val scene = text.asString.trim().removeSuffix(".").replace('’', '\'')
        log?.checking("caption")
        require(validCaption(scene))
        log?.checking("repeat")
        require(previous.none { it.equals(scene, ignoreCase = true) })
        log?.checking("usage")
        val usage = result["usage"].asJsonObject
        require(usage["is_byok"]?.asBoolean != true)
        val cost = usage["cost"].asJsonPrimitive
        require(cost.isNumber && cost.asString.length <= 24)
        val usd = cost.asBigDecimal
        require(usd.scale() in 0..16 && usd.signum() >= 0 && usd <= "0.0015".toBigDecimal())
        return ScenePlan(scene, usd.movePointRight(6).setScale(0, RoundingMode.CEILING).intValueExact())
    }
}
