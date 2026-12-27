"""Exercise the patched Java key store against in-memory storage only."""
import base64
import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


def synthetic_key(modulus):
    word = 1 << 32
    raw = (bytes([64, 0, 0, 0]) + (-pow(modulus, -1, word) % word).to_bytes(4, "little")
           + modulus.to_bytes(256, "little") + pow(2, 4096, modulus).to_bytes(256, "little")
           + (65537).to_bytes(4, "little"))
    return base64.b64encode(raw).decode(), hashlib.sha256(raw).hexdigest()


JDK = Path(os.environ.get("PRIMER_JDK", "/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home"))
BIN = JDK / "bin" if JDK.is_dir() else Path()


HARNESS = r"""
import java.util.*;
class Harness {
    static class Storage {
        Set<String> data = new HashSet<>();
        boolean fail;
        Set<String> keys() { return data; }
        Set<String> loadKeys() { return new HashSet<>(data); }
        Storage load() { return this; }
        void save(Set<String> keys) {
            if (!fail) data = new HashSet<>(keys);
        }
    }
    Storage mAuthEntries = new Storage(), mAdbKeyUser = new Storage(), mAuthStore = new Storage();
    Set<String> mSystemKeys = new HashSet<>();
    List<String> disconnected = new ArrayList<>();
    Set<String> getKeys() { return new HashSet<>(mAuthEntries.keys()); }
    void setLastConnectionTime(String key, long now) { mAuthEntries.keys().add(key); }
    void persistKeyStore() {
        mAdbKeyUser.save(getKeys());
        mAuthStore.save(getKeys());
    }
    // METHODS
    String run(String op, String arg) {
        return primerHosts(op, arg, 123L, disconnected::add);
    }
    void reject(String op, String arg) {
        try {
            run(op, arg);
            throw new AssertionError("accepted invalid request");
        } catch (IllegalArgumentException expected) {}
    }
    void check(String anchor, String id, String key, String user) {
        mSystemKeys.add(anchor + " owner@host");
        String builtin = "builtin " + id;
        assert run("list", null).equals(builtin);
        reject("add", anchor);
        reject("revoke", id);
        reject("add", "A".repeat(700));
        reject("add", key + " comment");
        reject("revoke", "*");
        assert run("add", key).equals("added " + user);
        reject("add", key);
        assert run("list", null).equals(builtin + "\nenrolled " + user);
        String alias = key + " other@host";
        mAuthEntries.keys().add(alias);
        assert run("revoke", user).equals("revoked " + user);
        assert new HashSet<>(disconnected).equals(Set.of(alias, key + " primer@enrolled"));
        assert run("list", null).equals(builtin);
        reject("revoke", user);
        for (Storage store : List.of(mAdbKeyUser, mAuthStore)) {
            store.fail = true;
            try {
                run("add", key);
                throw new AssertionError("reported success after failed write");
            } catch (IllegalStateException expected) {}
            store.fail = false;
            mAuthEntries.keys().clear();
            persistKeyStore();
        }
    }
    public static void main(String[] args) {
        new Harness().check(args[0], args[1], args[2], args[3]);
    }
}
"""


class HostManagementTest(unittest.TestCase):
    def test_patched_key_store(self):
        patch = Path(__file__).resolve().parents[1] / "hosts/maintenance.patch"
        added = "\n".join(line[1:] for line in patch.read_text().splitlines()
                          if line.startswith(("+", " ")))
        start = added.index("    static String primerId(")
        end = added.index("\n    }", added.index("    synchronized String primerHosts(", start))
        methods = added[start:end] + "\n    }"
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "Harness.java"
            source.write_text(HARNESS.replace("// METHODS", methods))
            subprocess.run([str(BIN / "javac"), source.name], cwd=folder, check=True, timeout=30)
            keys = (*synthetic_key(2**2048 - 1), *synthetic_key(2**2048 - 3))
            subprocess.run([str(BIN / "java"), "-ea", "-cp", folder, "Harness", *keys],
                           cwd=folder, check=True, timeout=30)
