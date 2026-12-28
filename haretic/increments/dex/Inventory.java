// JDK 17, run directly against the Android SDK apkanalyzer classpath.
import com.android.tools.smali.baksmali.Adaptors.ClassDefinition;
import com.android.tools.smali.baksmali.BaksmaliOptions;
import com.android.tools.smali.baksmali.formatter.BaksmaliWriter;
import com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.zip.*;

class Inventory {
    static final PrintWriter out = new PrintWriter(new BufferedWriter(
            new OutputStreamWriter(System.out, StandardCharsets.UTF_8)));
    static final BaksmaliOptions options = new BaksmaliOptions();

    static void record(String key, StringBuilder value) throws Exception {
        if (key.contains("\t") || key.contains("\r")) throw new IOException("bad name");
        var hash = MessageDigest.getInstance("SHA-256");
        out.println(key + "\t" + HexFormat.of().formatHex(
                hash.digest(value.toString().getBytes(StandardCharsets.UTF_8))));
        value.setLength(0);
    }

    static void inspect(byte[] data) throws Exception {
        var sum = new Adler32();
        sum.update(data, 12, data.length - 12);
        if ((int)sum.getValue() != java.nio.ByteBuffer.wrap(data).order(
                java.nio.ByteOrder.LITTLE_ENDIAN).getInt(8)) throw new IOException("DEX checksum");
        var dex = new DexBackedDexFile(null, data);
        for (var c : dex.getClasses()) {
            String target = System.getProperty("inspect");
            if (target != null && !target.equals(c.getType())) continue;
            var definition = new ClassDefinition(options, c);
            var text = new StringWriter();
            definition.writeTo(new BaksmaliWriter(text));
            if (definition.hadValidationErrors()) throw new IOException(c.getType());
            if (target != null) { out.print(text); continue; }
            // Keep flags and descriptors in metadata even for methods with code.
            var metadata = new StringBuilder();
            var body = new StringBuilder();
            String key = null;
            int count = 0;
            for (String line : text.toString().split("\n")) {
                if (line.startsWith(".method ")) {
                    if (key != null) throw new IOException("nested method");
                    key = c.getType() + "->" + line.substring(line.lastIndexOf(' ') + 1);
                    metadata.append(line).append('\n');
                }
                (key == null ? metadata : body).append(line).append('\n');
                if (line.equals(".end method")) {
                    if (key == null) throw new IOException("unexpected end");
                    record(key, body);
                    key = null;
                    count++;
                }
            }
            for (var method : c.getMethods()) count--;
            if (count != 0 || key != null) throw new IOException("incomplete " + c.getType());
            record(c.getType(), metadata);
        }
    }

    public static void main(String[] args) throws Exception {
        options.debugInfo = false;
        options.accessorComments = false;
        try (var jar = new ZipFile(args[0])) {
            for (int i = 1; i < args.length; i++) {
                try (var input = jar.getInputStream(jar.getEntry(args[i]))) {
                    inspect(input.readAllBytes());
                }
            }
        }
        out.flush();
        if (out.checkError()) throw new IOException("inventory output failed");
    }
}
