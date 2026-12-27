package com.android.server.wm;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

public final class RebootGuardTest {
    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    private static void concurrent(Path directory) throws Exception {
        int workers = 16;
        var pool = Executors.newFixedThreadPool(workers);
        var start = new CountDownLatch(1);
        List<Future<Boolean>> results = new ArrayList<>();
        try {
            for (int i = 0; i < workers; i++) {
                results.add(pool.submit(() -> {
                    start.await();
                    return new RebootGuard(directory.toFile()).reserve();
                }));
            }
            start.countDown();
            int reservations = 0;
            for (var result : results) {
                if (result.get(5, TimeUnit.SECONDS)) reservations++;
            }
            check(reservations == 1, "Expected one winner, got " + reservations);
        } finally {
            pool.shutdownNow();
        }
    }

    public static void main(String[] args) throws Exception {
        Path directory = Files.createTempDirectory("primer-recovery-");
        Path marker = directory.resolve("primer-recovery-attempted");
        var guard = new RebootGuard(directory.toFile());
        try {
            check(guard.reserve() && Files.isRegularFile(marker), "First reservation");
            check(!guard.reserve(), "Repeated reservation");
            check(!new RebootGuard(directory.toFile()).reserve(), "Fresh instance");
            guard.clear();
            guard.clear();
            check(Files.notExists(marker), "Clear marker");
            concurrent(directory);
            check(!guard.reserve(), "Concurrent reservation persisted");
            guard.clear();

            var missing = new RebootGuard(directory.resolve("missing").toFile());
            check(!missing.reserve(), "Missing directory");
            missing.clear();
            check(Files.notExists(directory.resolve("missing")), "Unexpected directory creation");
            Files.createFile(marker);
            check(!new RebootGuard(marker.toFile()).reserve(), "Non-directory storage");
            check(!guard.reserve(), "Existing marker");
            var original = Files.getPosixFilePermissions(directory);
            try {
                Files.setPosixFilePermissions(directory, PosixFilePermissions.fromString("r-x------"));
                if (!Files.isWritable(directory)) {
                    guard.clear();
                    check(Files.exists(marker), "Removed protected marker");
                }
            } finally {
                Files.setPosixFilePermissions(directory, original);
            }
            guard.clear();
            try {
                Files.setPosixFilePermissions(directory, PosixFilePermissions.fromString("r-x------"));
                if (!Files.isWritable(directory)) {
                    check(!guard.reserve(), "Unwritable directory");
                } else {
                    System.out.println("SKIP unwritable directory under privileged account");
                }
            } finally {
                Files.setPosixFilePermissions(directory, original);
            }
            check(guard.reserve(), "Rearmed after cleanup");
            System.out.println("PASS_HOST reboot guard persistence, concurrency and storage failures");
        } finally {
            Files.deleteIfExists(marker);
            Files.deleteIfExists(directory);
        }
    }
}
