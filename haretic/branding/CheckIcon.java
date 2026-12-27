import java.awt.image.BufferedImage;
import java.io.File;
import java.io.InputStream;
import java.util.Arrays;
import java.util.zip.ZipFile;
import javax.imageio.ImageIO;

/** AAPT can recompress PNG files. Compare decoded pixels in the actual APK. */
class CheckIcon {
    private static int[] pixels(BufferedImage image, int w, int h) {
        if (image == null || image.getWidth() != w || image.getHeight() != h) {
            throw new IllegalArgumentException("Expected " + w + " x " + h + " artwork");
        }
        return image.getRGB(0, 0, w, h, null, 0, w);
    }

    private static void check(ZipFile apk, String entry, String name, int w, int h) throws Exception {
        int[] source = pixels(ImageIO.read(new File(name)), w, h);
        try (InputStream file = apk.getInputStream(apk.getEntry(entry))) {
            if (!Arrays.equals(source, pixels(ImageIO.read(file), w, h))) {
                throw new IllegalArgumentException("APK image differs from " + name);
            }
        }
    }

    public static void main(String[] args) throws Exception {
        try (ZipFile apk = new ZipFile(args[0])) {
            check(apk, args[1], "Primer-Icon.png", 1024, 1024);
            check(apk, args[2], "Primer-Boot.png", 480, 640);
        }
    }
}
