package android.os;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

public class Handler {
    private record Message(long when, Runnable task) {}
    private final List<Message> queue = new ArrayList<>();

    public boolean post(Runnable task) { return postDelayed(task, 0); }

    public synchronized boolean postDelayed(Runnable task, long delay) {
        queue.add(new Message(SystemClock.now + delay, task));
        notifyAll();
        return true;
    }

    public synchronized void removeCallbacks(Runnable task) {
        queue.removeIf(message -> message.task == task);
    }

    public synchronized int pending() { return queue.size(); }

    public synchronized void awaitPost() throws InterruptedException {
        if (queue.isEmpty()) wait(5000);
        if (queue.isEmpty()) throw new AssertionError("Missing recovery callback");
    }

    public synchronized void advance(long millis) {
        long end = SystemClock.now + millis;
        for (int count = 0; count < 1000; count++) {
            var next = queue.stream().min(Comparator.comparingLong(Message::when));
            if (next.isEmpty() || next.get().when > end) {
                SystemClock.now = end;
                return;
            }
            var message = next.get();
            queue.remove(message);
            SystemClock.now = Math.max(SystemClock.now, message.when);
            message.task.run();
        }
        throw new AssertionError("Unbounded handler loop");
    }
}
