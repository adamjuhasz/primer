import java.awt.image.BufferedImage;
import java.io.BufferedOutputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import javax.imageio.ImageIO;

/** Export the original, unscaled pixels for the MediaTek splash container. */
class BootPixels {
    public static void main(String[] args) throws Exception {
        BufferedImage frame = ImageIO.read(Path.of(args[0]).toFile());
        if (frame == null || frame.getWidth() != 480 || frame.getHeight() != 640) {
            throw new IllegalArgumentException("Expected the exact 480 x 640 boot screen");
        }
        try (OutputStream rgb = new BufferedOutputStream(Files.newOutputStream(Path.of(args[1])))) {
            for (int y = 0; y < 640; y++) for (int x = 0; x < 480; x++) {
                int pixel = frame.getRGB(x, y);
                if ((pixel >>> 24) != 255) throw new IllegalArgumentException("Expected opaque art");
                rgb.write(pixel >> 16);
                rgb.write(pixel >> 8);
                rgb.write(pixel);
            }
        }
    }
}
