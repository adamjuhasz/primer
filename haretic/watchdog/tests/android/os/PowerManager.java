package android.os;
import java.util.concurrent.CountDownLatch;
public class PowerManager {
    public boolean interactive = true;
    public boolean denied;
    public int attempts;
    public final CountDownLatch called = new CountDownLatch(1);

    public boolean isInteractive() { return interactive; }

    public void reboot(String reason) {
        attempts++;
        called.countDown();
        if (denied) throw new SecurityException();
    }
}
