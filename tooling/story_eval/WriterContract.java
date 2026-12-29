// Offline line protocol. Run the real Kotlin request builder and validator without an API key.
import com.google.gson.*;
import java.io.*;
import java.util.*;
import java.nio.charset.StandardCharsets;
import org.primer.illustrations.*;

public final class WriterContract {
    private static final Gson GSON = new Gson();
    private static final String FIXTURE = "fixture-not-an-api-key-503288";

    // Diagnostics only. A failed whole response never supplies a usable prefix.
    private static void diagnose(JsonObject input, List<StoryPage> history, JsonObject result) {
        try {
            String output = input.get("output").getAsString();
            var entries = JsonParser.parseString(output).getAsJsonObject().getAsJsonArray("pages");
            result.addProperty("count", entries.size());
            var bad = new JsonArray();
            var repeats = new JsonArray();
            var wrongHero = new JsonArray();
            var seen = new ArrayList<>(history.subList(Math.max(0, history.size() - 5), history.size()));
            for (int i = 0; i < Math.min(entries.size(), 10); i++) {
                try {
                    var page = StoryPage.Companion.decode(entries.get(i).toString().getBytes(StandardCharsets.UTF_8));
                    if (!MaplePromptKt.character(page.getScene()).equals(input.get("hero").getAsString()))
                        wrongHero.add(i + 1);
                    if (seen.stream().anyMatch(page::repeats)) repeats.add(i + 1);
                    seen.add(page);
                } catch (Exception invalid) {
                    bad.add(i + 1);
                }
            }
            result.add("invalid", bad);
            result.add("repeated", repeats);
            result.add("wrongHero", wrongHero);
        } catch (Exception malformed) {
            result.addProperty("malformed", true);
        }
    }

    private static JsonObject run(JsonObject input) throws Exception {
        JsonObject result = new JsonObject();
        List<StoryPage> history = new ArrayList<>();
        for (var page : input.getAsJsonArray("history"))
            history.add(StoryPage.Companion.decode(page.toString().getBytes(StandardCharsets.UTF_8)));
        var client = new NextScene((path, body, key) -> {
            if (!path.equals("/chat/completions") || !key.equals(FIXTURE)) throw new AssertionError();
            var request = JsonParser.parseString(new String(body, StandardCharsets.UTF_8)).getAsJsonObject();
            result.add("request", request);
            // Python checks the actual provider envelope and model identity separately.
            // Only normalize the model for the reader's allowlist.
            var message = Map.of("content", input.has("output") ? input.get("output").getAsString() : "");
            var choice = Map.of("finish_reason", "stop", "message", message);
            return GSON.toJson(Map.of("usage", Map.of("cost", 0), "choices", List.of(choice),
                    "model", request.get("model"))).getBytes(StandardCharsets.UTF_8);
        });
        boolean retry = input.get("retry").getAsBoolean();
        List<String> openings = new ArrayList<>();
        for (var scene : input.getAsJsonArray("openings")) openings.add(scene.getAsString());
        boolean batch = input.has("batch") && input.get("batch").getAsBoolean();
        boolean rhythm = input.has("rhythm") && input.get("rhythm").getAsBoolean();
        if (rhythm && !batch) throw new IllegalArgumentException("Expected a batch");
        try {
            if (batch) {
                var plan = client.planBatch$illustrations_debug(FIXTURE, input.get("hero").getAsString(),
                        history, history.size() + 1, openings,
                        input.has("idea") ? input.get("idea").getAsString() : null, null, retry);
                if (input.has("output")) {
                    var pages = new JsonArray();
                    var speech = new JsonArray();
                    for (var page : plan.getPages()) {
                        pages.add(JsonParser.parseString(new String(page.encode(), StandardCharsets.UTF_8)));
                        if (rhythm) speech.add(page.speech());
                    }
                    if (rhythm) result.add("speech", speech);
                    result.add("pages", pages);
                }
            } else {
                var plan = history.isEmpty()
                ? client.opening$illustrations_debug(FIXTURE, input.get("hero").getAsString(), openings, null, retry)
                : client.planPage$illustrations_debug(FIXTURE, history, null, retry, history.size()+1,
                    input.has("idea") ? input.get("idea").getAsString() : null);
                if (input.has("output")) {
                    var page = plan.getPage();
                    result.add("page", JsonParser.parseString(new String(page.encode(), StandardCharsets.UTF_8)));
                    result.addProperty("speech", page.speech());
                }
            }
        } catch (Exception e) {
            if (!(e instanceof UnusableScene)) throw e;
            if (batch && input.has("output")) diagnose(input, history, result);
        }
        if (!result.has("request")) throw new AssertionError();
        return result;
    }

    public static void main(String[] args) throws Exception {
        try (var reader = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8))) {
            for (String line; (line = reader.readLine()) != null;)
                System.out.println(run(JsonParser.parseString(line).getAsJsonObject()));
        }
    }
}
