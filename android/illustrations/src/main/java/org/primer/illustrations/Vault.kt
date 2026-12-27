package org.primer.illustrations

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.io.File
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

internal class Vault(root: File) {
    private val file = File(root, "router.bin")
    private val alias = "primer-openrouter-v1"
    private fun store() = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
    fun saved() = file.exists()

    fun forget() {
        store().deleteEntry(alias)
        if (saved()) check(file.delete())
    }

    private fun newKey(name: String = alias): SecretKey {
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(name, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build()
        )
        return generator.generateKey()
    }

    /** Exercise this ROM's Keystore without opening or replacing any adult credential. */
    fun checkStorage() {
        val probe = "$alias-probe"
        val test = ByteArray(32).also { java.security.SecureRandom().nextBytes(it) }
        try {
            val encoder = Cipher.getInstance("AES/GCM/NoPadding")
            encoder.init(Cipher.ENCRYPT_MODE, newKey(probe))
            val ciphertext = encoder.doFinal(test)
            val decoder = Cipher.getInstance("AES/GCM/NoPadding")
            decoder.init(Cipher.DECRYPT_MODE, store().getKey(probe, null), GCMParameterSpec(128, encoder.iv))
            check(decoder.doFinal(ciphertext).contentEquals(test))
        } finally {
            store().deleteEntry(probe)
        }
    }

    fun save(value: String) {
        check(!saved())
        require(value.matches(Regex("sk-or-v1-[a-f0-9]{64}")))
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, newKey())
        require(cipher.iv.size == 12)
        file.writeSafely(cipher.iv + cipher.doFinal(value.toByteArray()))
    }

    fun load(): String {
        check(file.length() in 29..300)
        val bytes = file.readBytes()
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, store().getKey(alias, null), GCMParameterSpec(128, bytes, 0, 12))
        return cipher.doFinal(bytes, 12, bytes.size - 12).decodeToString()
    }
}
