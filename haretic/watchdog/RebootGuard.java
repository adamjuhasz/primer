package com.android.server.wm;

import java.io.File;
import java.io.IOException;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;

/** A single recovery attempt shared across system_server restarts and reboots. */
final class RebootGuard {
    private final Path directory;
    private final Path marker;

    RebootGuard(File directory) {
        this.directory = directory.toPath();
        marker = this.directory.resolve("primer-recovery-attempted");
    }

    boolean reserve() {
        // CREATE_NEW is atomic across processes. Keep the marker even on a sync failure.
        try (FileChannel parent = openDirectory()) {
            try (FileChannel file = FileChannel.open(marker, StandardOpenOption.CREATE_NEW,
                    StandardOpenOption.WRITE)) {
                file.force(true);
            }
            parent.force(true);
            return true;
        } catch (IOException | SecurityException | UnsupportedOperationException e) {
            return false;
        }
    }

    void clear() {
        try (FileChannel parent = openDirectory()) {
            if (Files.deleteIfExists(marker)) {
                parent.force(true);
            }
        } catch (IOException | SecurityException | UnsupportedOperationException e) {
            // A failed cleanup must never trigger a reboot or remove unrelated files.
        }
    }

    private FileChannel openDirectory() throws IOException {
        if (!Files.isDirectory(directory, LinkOption.NOFOLLOW_LINKS)) {
            throw new IOException("Missing recovery directory");
        }
        return FileChannel.open(directory, StandardOpenOption.READ, LinkOption.NOFOLLOW_LINKS);
    }
}
