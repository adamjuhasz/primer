package android.os;
import java.util.function.Consumer;
public class RemoteCallback {
    private final Consumer<Object> callback;
    private final Handler handler;

    public RemoteCallback(Consumer<Object> callback, Handler handler) {
        this.callback = callback;
        this.handler = handler;
    }

    public void sendResult(Object result) {
        handler.post(() -> callback.accept(result));
    }
}
