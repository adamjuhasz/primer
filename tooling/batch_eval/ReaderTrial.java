// JVM integration trial of the reader's actual Kotlin billing, text, audio and refill paths.
// Native UI, microphone, Android bitmap decoder and physical playback are deliberately absent.
import org.primer.illustrations.*;
import com.google.gson.JsonParser;
import java.awt.image.BufferedImage;
import java.awt.RenderingHints;
import javax.imageio.ImageIO;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import kotlin.Unit;
import kotlin.jvm.functions.Function1;

class ReaderTrial {
    private final ExecutorService writer = Executors.newSingleThreadExecutor();
    private final ExecutorService speakers = Executors.newFixedThreadPool(2);
    private final Map<String,Integer> remaining = new HashMap<>(
        Map.of("/images", 20, "/audio/speech", 20, "/chat/completions", 4));
    private final long start = System.nanoTime();
    private final Path root;
    private final String token;
    private final PrintWriter events;
    private final Function1<String, Unit> progress = stage -> Unit.INSTANCE;

    ReaderTrial(Path root, String token) throws IOException {
        this.root = root;
        this.token = token;
        Files.createDirectory(root);
        events = new PrintWriter(Files.newBufferedWriter(root.resolve("events.csv")), true);
        events.println("elapsed_ms,event,index");
    }

    private long elapsed() { return (System.nanoTime() - start) / 1_000_000; }
    private synchronized void mark(String name, int index) {
        events.println(elapsed() + "," + name + "," + index);
    }

    private byte[] post(String path, byte[] payload, String key) {
        // A fresh directory and exclusive Kotlin journals prevent replay. Each slot can
        // have two writer attempts only for a definite bad response. No HTTP retries.
        synchronized (remaining) {
            var request = JsonParser.parseString(new String(payload, java.nio.charset.StandardCharsets.UTF_8)).getAsJsonObject();
            String expected = switch(path) {
                case "/images" -> "black-forest-labs/flux-3-image-klein";
                case "/chat/completions" -> "meta/muse-ember-1.1";
                case "/audio/speech" -> "elevenlabs/eleven-v4-turbo";
                default -> throw new IllegalArgumentException();
            };
            if (!expected.equals(request.get("model").getAsString()) || payload.length > 800000 ||
                !key.equals(token) || remaining.compute(path, (p,n) -> n-1) < 0)
                throw new IllegalStateException("Dispatch refused");
            // Limit the host experiment only. The reader has no provider output-token ceiling.
            if (path.equals("/chat/completions")) {
                if (!request.getAsJsonObject("reasoning").get("effort").getAsString().equals("low") ||
                    !request.getAsJsonObject("response_format").getAsJsonObject("json_schema").get("strict").getAsBoolean())
                    throw new IllegalStateException("Unexpected writer request");
                var prompt = request.getAsJsonArray("messages").get(0).getAsJsonObject().get("content").getAsString();
                var schema = request.getAsJsonObject("response_format").getAsJsonObject("json_schema").get("schema");
                if (!JsonParser.parseString(prompt.substring(prompt.lastIndexOf('\n')+1)).equals(schema))
                    throw new IllegalStateException("Embedded schema differs");
                request.addProperty("max_tokens", 12000);
                request.getAsJsonObject("provider").add("max_price",
                    JsonParser.parseString("{\"prompt\":1,\"completion\":5,\"request\":0}"));
                payload = request.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8);
            }
        }
        return RouterKt.request(path, payload, key);
    }

    private static byte[] normalize(byte[] bytes) {
        try (var input = ImageIO.createImageInputStream(new ByteArrayInputStream(bytes))) {
            var decoder = ImageIO.getImageReadersByFormatName("JPEG").next();
            try {
                decoder.setInput(input);
                int w = decoder.getWidth(0), h = decoder.getHeight(0);
                if (w < 320 || h < 320 || w > 4096 || h > 4096 || w*h > 12000000)
                    throw new IOException("Dimensions");
                var target = new BufferedImage(480, 640, BufferedImage.TYPE_INT_RGB);
                var canvas = target.createGraphics();
                try {
                    double scale = Math.max(480d/w, 640d/h);
                    int x = (int)Math.round(w*scale), y = (int)Math.round(h*scale);
                    canvas.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BICUBIC);
                    canvas.drawImage(decoder.read(0), (480-x)/2, (640-y)/2, x, y, null);
                } finally { canvas.dispose(); }
                var out = new ByteArrayOutputStream();
                if (!ImageIO.write(target,"jpeg",out)) throw new IOException();
                return out.toByteArray();
            } finally { decoder.dispose(); }
        } catch (IOException e) { throw new UncheckedIOException(e); }
    }

    private static long clipMs(File clip) throws Exception {
        var probe = new ProcessBuilder("ffprobe", "-v","error","-of","csv=p=0",
            "-show_entries","format=duration",clip.getAbsolutePath()).start();
        if (!probe.waitFor(8, TimeUnit.SECONDS) || probe.exitValue() != 0) throw new IOException();
        long ms = Math.round(1000*Double.parseDouble(new String(probe.getInputStream().readAllBytes()).trim()));
        if (ms <= 0 || ms > 120000) throw new IOException();
        return ms;
    }

    private void run() throws Exception {
        var voice = new StorySpeech(root.resolve("story-2").toFile(), 2, new SpeechRouter(this::post),
            speakers, Runnable::run, choices -> "sarah");
        var book = new MapleBook(root.toFile(), ReaderTrial::normalize, new Router(this::post),
            new NextScene(this::post), 2, voice, true);
        book.advance(0, () -> token, () -> true, progress);
        List<Future<?>> fills = new ArrayList<>();
        for (int slot = 0; slot <= 19; slot++) {
            if (slot > 0) {
                long tap = elapsed();
                mark("tap",slot);
                Integer next = book.awaitCached(slot-1, new CompletableFuture<>(), () -> true);
                if (!Integer.valueOf(slot).equals(next)) throw new IllegalStateException("Unavailable slot " + slot);
                mark("offered",slot);
                // Simulate the reader's earliest decode and 560 ms return.
                Thread.sleep(Math.max(0,tap+1440-elapsed()));
                book.page(slot);
                Thread.sleep(560);
                book.seen(slot);
            }
            mark("display",slot);
            if (slot == 0 || slot == 4 || slot == 9) {
                final int from = slot;
                fills.add(writer.submit(() -> {
                    mark("window_start",from);
                    book.prepareWindow(from, () -> token, () -> true, progress);
                    mark("window_end",from);
                }));
            }
            var clip = new CompletableFuture<File>();
            book.narration(slot, file -> { clip.complete(file); return Unit.INSTANCE; });
            File audio = Objects.requireNonNull(clip.get(6, TimeUnit.SECONDS));
            long ready = elapsed();
            mark("audio",slot);
            long duration = clipMs(audio);
            System.out.printf("%d %d %d%n",slot,ready,duration);
            Thread.sleep(Math.max(0,ready+duration-elapsed()));
        }
        for (var f : fills) f.get();
        mark("end",19);
        System.out.println(book.status());
    }

    public static void main(String[] args) {
        int result = 1;
        try {
            if (!Arrays.equals(args, new String[]{"--live"})) throw new IllegalArgumentException();
            String key = new BufferedReader(new InputStreamReader(System.in)).readLine();
            if (key == null || !key.matches("sk-or-[A-Za-z0-9_-]+")) throw new IllegalArgumentException();
            var trial = new ReaderTrial(Path.of("bench/results/reader-pip-ember"), key);
            trial.run();
            result = 0;
        } catch (Exception e) {
            System.err.println("Trial stopped. Inspect local receipts. " + e.getClass().getSimpleName());
            for (var frame : e.getStackTrace()) if (frame.getClassName().startsWith("org.primer.") ||
                frame.getClassName().equals("ReaderTrial")) System.err.println(frame);
        }
        System.exit(result);
    }
}
