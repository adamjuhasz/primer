import java.awt.image.BufferedImage;
import java.io.BufferedOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.zip.ZipFile;
import javax.imageio.ImageIO;

/** Decode every supplied frame and export the first for the MediaTek splash. */
class BootPixels {
    public static void main(String[] args) throws Exception {
        try (ZipFile zip = new ZipFile(args[0])) {
            var entries = zip.entries();
            while (entries.hasMoreElements()) {
                var entry = entries.nextElement();
                if (entry.getName().equals("desc.txt")) continue;
                try (InputStream stream = zip.getInputStream(entry)) {
                    BufferedImage frame = ImageIO.read(stream);
                    if (frame == null || frame.getWidth() != 480 || frame.getHeight() != 640
                            || frame.getColorModel().hasAlpha()) {
                        throw new IllegalArgumentException("Invalid frame " + entry.getName());
                    }
                    if (entry.getName().equals("part0/0000.png")) export(frame, Path.of(args[1]));
                }
            }
        }
    }

    static void export(BufferedImage frame, Path path) throws Exception {
        try (OutputStream rgb = new BufferedOutputStream(Files.newOutputStream(path))) {
            for (int y = 0; y < 640; y++) for (int x = 0; x < 480; x++) {
                int pixel = frame.getRGB(x, y);
                rgb.write(pixel >> 16);
                rgb.write(pixel >> 8);
                rgb.write(pixel);
            }
        }
    }
}
