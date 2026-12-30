# Importing offline TEST books

This is the [signed pack](PACK_FORMAT.md) path for the offline Android reader. The supervised R1 uses a separate [story archive](R1_BOOK.md#generation-and-storage).

The [Kotlin JVM module](../android/content) accepts a single private input stream per install. The caller owns the stream, supplies pinned P-256 SPKI public keys and a full JPEG decoder, and keeps all operations off the UI thread. Use one store instance per private directory. The test harness supplies the fixture key. The module contains no embedded trust roots or ingress.

## Verification

The importer accepts the v1 STORE-only ZIP dialect. Reading each fixed-size local header checks name, compression, flags, declared size and CRC before accepting the member. The central directory and footer must match the local records exactly. The verifier bounds the entire archive at 60 MiB, the manifest at 256 KiB and each image at 512 KiB. For an unknown-length stream, the importer reads at most one byte beyond the cap to detect overflow. There is no extraction step.

The key selector is bounded ASCII. JCA verifies the original manifest bytes with SHA256withECDSA after checking the SPKI and DER encodings. The signed grammar fixes the field order, page sequence, dimensions, MIME type and path. Only 1–100 pages are valid. Each page must match its signed SHA-256 and byte count.

The baseline 4:2:0 JPEG validator checks the marker sequence and consumes all 7,200 expected blocks including the final padding. This catches a truncated scan with a replacement end marker that a tolerant decoder can conceal. The caller also performs a full decode. Random page reads use offsets and recheck SHA-256 before returning bytes.

## Commit and recovery

Three reusable slots hold the current book, previous book and a spare. A bounded copy to `pack.tmp` checks available space and flushes the file. After validation, the importer atomically moves it into the spare slot and flushes the directory. The active pointer is a separate checksummed record with slot numbers, signed manifest digests and high-water revisions for up to 1,024 distinct pack IDs. The importer flushes and atomically replaces this pointer, then flushes the directory again. The pointer rename is the commit point.

An interruption before the commit leaves the original pointer intact. A later interruption can leave the new pointer in place. After any ambiguous I/O failure, reopen and inspect the store before retrying. Recovery reads only the selected slots, revalidating their signatures and contents. When the current slot fails, the previous slot is tried. A missing or damaged pointer with retained packs fails closed. A null result requests the app's built-in fallback.

The caller must authorize an explicit rollback. The previous book must still verify and match the retained manifest digest. Rollback preserves revision history. The pointer checksum protects against accidental corruption. A privileged actor replacing the entire private directory can defeat local revision history.

## Tests

With the [local environment](../tooling/env.sh) active, `android/gradlew -p android :content:test` exercises shared fixtures, title and revision limits, full host decode, random reads, oversized streams, simulated storage exhaustion, six interruption points, missing pointers, signed slot substitution and rollback. The simulated interruptions exercise recovery logic on a host filesystem. Actual power-loss durability depends on device filesystem behavior.

The debug instrumentation class `org.primer.book.ImportTest` uses Android BitmapFactory and a separate temporary private directory. It checks both positive packs, all shared negatives, interrupted input, active-slot truncation, rollback and empty trust. It runs in [the guarded emulator exercise](IMPLEMENTATION_PLAN.md#offline-reader).
