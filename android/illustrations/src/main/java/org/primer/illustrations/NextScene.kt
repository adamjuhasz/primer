package org.primer.illustrations

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import java.math.BigInteger

internal class UnusableScene(val micros: BigInteger?) : Exception()

internal data class ScenePlan(val scene: String, val micros: BigInteger?)

/** A single short visual beat. No chat history, tap coordinates or user-authored prompts. */
class NextScene(private val transport: (String, ByteArray?, String?) -> ByteArray = ::request) {
    companion object {
        internal const val HISTORY_SIZE = 5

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
        private fun validCaption(scene: String) = scene.length <= 180 && Regex("""\b(Maple|Moss)\b""").containsMatchIn(scene) && caption.matches(scene) &&
            !scene.endsWith(',') && !forbidden.containsMatchIn(scene)
        internal fun isGenerated(scene: String) = scene in scenes || validCaption(scene)

        private const val instructions =
            "Maple is a gentle honey brown bear cub with round ears, a red scarf and a cream muzzle. " +
            "Improvise an ongoing illustrated adventure for a toddler. Recent scenes are in chronological order. " +
            "Jump ahead to a major new event on every page. Carry one thread from the latest scene " +
            "and show what it leads to. Skip the steps in between. A whole journey can happen offscreen. " +
            "Show Maple already doing something surprising at the destination, solving a playful problem, " +
            "or discovering what a new friend or magical object can do. Make the change obvious in one picture. " +
            "If the last pages were journeys, show what happens on arrival. If a problem was solved, " +
            "let a new adventure grow from the result. Vary the activity. Avoid tiny steps and repeated " +
            "discoveries. Never recap, repeat or end the story. " +
            "Return only one short English scene, about 8 to 14 words, starting with Maple and a verb. " +
            "Keep it gentle and playful. No dialogue, lettering or explanation."
    }

    internal fun plan(key: String, previous: List<String>, log: InferenceLog? = null, retry: Boolean = false): ScenePlan {
        require(previous.isNotEmpty() && previous.all { isGenerated(it) })
        val hero = character(previous.last())
        require(previous.all { character(it) == hero })
        val brief = if (hero == "Maple") instructions else instructions
            .replace("Maple", "Moss")
            .replace("honey brown bear cub with round ears, a red scarf and a cream muzzle",
                "teal dinosaur with sunny yellow back plates and a cream belly")
        val recent = previous.takeLast(HISTORY_SIZE)
        val guidance = if (retry) "$brief Give a fresh, complete scene in one short line. " +
            "Start with $hero. Do not repeat a recent scene or explain your answer." else brief
        val payload = JsonObject().apply {
            addProperty("model", WRITER_MODEL)
            addProperty("temperature", 0.9)
            add("reasoning", JsonObject().apply { addProperty("effort", "low"); addProperty("exclude", true) })
            add("provider", JsonObject().apply {
                add("only", JsonArray().apply { add("deepinfra/fp8") })
                addProperty("allow_fallbacks", false)
                addProperty("data_collection", "deny")
            })
            add("messages", JsonArray().apply {
                add(JsonObject().apply { addProperty("role", "system"); addProperty("content", guidance) })
                add(JsonObject().apply { addProperty("role", "user"); addProperty("content", recent.joinToString("\n")) })
            })
        }
        val result = infer(transport, "/chat/completions", payload, key, log)
        require(result["model"].asString == WRITER_MODEL && result["provider"].asString == "DeepInfra")
        val choice = result["choices"].asJsonArray.single().asJsonObject
        log?.checking("usage")
        require(result["usage"]?.takeUnless { it.isJsonNull }?.asJsonObject?.get("is_byok")?.asBoolean != true)
        val cost = result.reportedPrice()?.toMicros()
        log?.checking("finish")
        val reason = choice["finish_reason"].asString
        val msg = choice["message"].asJsonObject
        require(listOf("refusal", "tool_calls", "function_call").all { msg[it]?.isJsonNull != false })
        if (reason == "length") throw UnusableScene(cost)
        require(reason == "stop")
        log?.checking("message")
        val text = msg["content"]
        if (text == null || text.isJsonNull) throw UnusableScene(cost)
        require(text.isJsonPrimitive && text.asJsonPrimitive.isString)
        val scene = text.asString.trim().removeSuffix(".").replace('’', '\'')
        log?.checking("caption")
        if (!validCaption(scene) || character(scene) != hero) throw UnusableScene(cost)
        log?.checking("repeat")
        if (previous.any { it.equals(scene, ignoreCase = true) }) throw UnusableScene(cost)
        return ScenePlan(scene, cost)
    }
}
