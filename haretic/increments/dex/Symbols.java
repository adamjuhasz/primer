// HOST diagnostic. Inventory every definition and reference, including private symbols.
import com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.zip.ZipFile;

class Symbols {
    public static void main(String[] args) throws Exception {
        var out = new PrintWriter(new BufferedWriter(
                new OutputStreamWriter(System.out, StandardCharsets.UTF_8)));
        try (var jar = new ZipFile(args[0])) {
            for (int i = 1; i < args.length; i++) {
                try (var input = jar.getInputStream(jar.getEntry(args[i]))) {
                    var dex = new DexBackedDexFile(null, input.readAllBytes());
                    for (var c : dex.getClasses()) {
                        out.println(c.getType() + "\t" + c.getAccessFlags() + " "
                                + c.getSuperclass() + " " + c.getInterfaces());
                        for (var f : c.getFields()) out.println(f + "\t" + f.getAccessFlags());
                        for (var m : c.getMethods()) out.println(m + "\t" + m.getAccessFlags());
                    }
                    for (var t : dex.getTypeSection()) out.println(t + "\tref");
                    for (var f : dex.getFieldSection()) out.println(f + "\tref");
                    for (var m : dex.getMethodSection()) out.println(m + "\tref");
                }
            }
        }
        out.flush();
        if (out.checkError()) throw new IOException("symbol output failed");
    }
}
