import java.awt.image.BufferedImage;
import java.io.File;
import java.io.InputStream;
import java.util.Arrays;
import java.util.zip.ZipFile;
import javax.imageio.ImageIO;

/** AAPT can recompress PNG files. Compare decoded pixels in the actual APK. */
class CheckIcon {
    private static int[] pixels(BufferedImage image) {
        if (image == null || image.getWidth() != 1024 || image.getHeight() != 1024) {
            throw new IllegalArgumentException("Expected the 1024 x 1024 Primer icon");
        }
        return image.getRGB(0, 0, 1024, 1024, null, 0, 1024);
    }

    public static void main(String[] args) throws Exception {
        int[] source = pixels(ImageIO.read(new File("Primer-Icon.png")));
        try (ZipFile apk = new ZipFile(args[0]);
             InputStream file = apk.getInputStream(apk.getEntry(args[1]))) {
            if (!Arrays.equals(source, pixels(ImageIO.read(file)))) {
                throw new IllegalArgumentException("APK icon differs from Primer-Icon.png");
            }
        }
    }
}
