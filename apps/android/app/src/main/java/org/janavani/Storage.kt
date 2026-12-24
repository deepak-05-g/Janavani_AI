package org.janavani

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Insert
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.Transaction
import androidx.room.Upsert
import androidx.room.withTransaction
import kotlinx.coroutines.flow.Flow
import net.zetetic.database.sqlcipher.SupportOpenHelperFactory
import java.io.File
import java.security.KeyStore
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class KeyUnavailableException(message: String, cause: Throwable? = null) :
    IllegalStateException(message, cause)

@Entity
data class Draft(@PrimaryKey val form: String, val state: String)

@Entity
data class Snapshot(@PrimaryKey val id: String, val body: String)

@Entity
data class Pending(
    @PrimaryKey val id: String,
    val status: String = "queued",
    val detail: String = "",
    val attempts: Int = 0,
)

@Entity
data class Receipt(@PrimaryKey val id: String, val received: String)

@Entity
data class Connection(@PrimaryKey val slot: Int = 1, val base: String, val token: String)

@Dao
interface Records {
    @Upsert suspend fun save(draft: Draft)
    @Query("SELECT * FROM Draft") fun drafts(): Flow<List<Draft>>
    @Query("SELECT * FROM Draft WHERE form=:form") suspend fun draft(form: String): Draft?
    @Query("DELETE FROM Draft WHERE form=:form") suspend fun clear(form: String): Int
    @Insert suspend fun snapshot(row: Snapshot)
    @Insert suspend fun enqueue(row: Pending)
    @Insert suspend fun receipt(row: Receipt)
    @Upsert suspend fun configure(settings: Connection)
    @Query("SELECT * FROM Connection WHERE slot=1") suspend fun connection(): Connection?
    @Query("SELECT * FROM Pending") fun observe(): Flow<List<Pending>>
    @Query("SELECT * FROM Receipt") fun receipts(): Flow<List<Receipt>>
    @Query("SELECT * FROM Pending WHERE status='queued'") suspend fun queued(): List<Pending>
    @Query("SELECT * FROM Pending") suspend fun allPending(): List<Pending>
    @Query("SELECT * FROM Receipt") suspend fun allReceipts(): List<Receipt>
    @Query("SELECT * FROM Snapshot") suspend fun snapshots(): List<Snapshot>
    @Query("UPDATE Pending SET status='queued', detail='' WHERE status='auth'") suspend fun resumeAuth()
    @Query("UPDATE Pending SET status='queued', detail='' WHERE id=:id") suspend fun requeue(id: String)
    @Query("UPDATE Pending SET status=:status, detail=:detail, attempts=attempts+1 WHERE id=:id")
    suspend fun updatePending(id: String, status: String, detail: String)
    @Query("SELECT * FROM Snapshot WHERE id=:id") suspend fun snapshotFor(id: String): Snapshot?
    @Query("DELETE FROM Snapshot WHERE id=:id") suspend fun discard(id: String)
    @Query("DELETE FROM Pending WHERE id=:id") suspend fun delivered(id: String)

    @Transaction
    suspend fun confirm(form: String, row: Snapshot) {
        check(clear(form) == 1)
        snapshot(row)
        enqueue(Pending(row.id))
    }

    @Transaction
    suspend fun acknowledge(row: Receipt) {
        receipt(row)
        discard(row.id)
        delivered(row.id)
    }
}

internal const val DB_NAME = "janavani.db"
internal const val KEY_ALIAS = "janavani.wrap.v1"
private const val WRAPPED_KEY_FILE = "wrapped-key"

internal fun databaseKey(
    context: Context,
    dbName: String = DB_NAME,
    keyAlias: String = KEY_ALIAS,
    wrappedFileName: String = WRAPPED_KEY_FILE,
): ByteArray {
    val file = AtomicFile(File(context.noBackupFilesDir, wrappedFileName))
    val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
    val cipher = Cipher.getInstance("AES/GCM/NoPadding")
    if (file.baseFile.exists()) {
        try {
            val bytes = file.readFully()
            if (bytes.size <= 12) throw KeyUnavailableException("Wrapped database key is corrupt.")
            val key = store.getKey(keyAlias, null) as? SecretKey
                ?: throw KeyUnavailableException("Android Keystore wrapping key is missing.")
            cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, bytes, 0, 12))
            return cipher.doFinal(bytes, 12, bytes.size - 12)
        } catch (exc: KeyUnavailableException) {
            throw exc
        } catch (exc: Exception) {
            throw KeyUnavailableException("Cannot unlock encrypted storage with Android Keystore.", exc)
        }
    }
    if (context.getDatabasePath(dbName).exists()) {
        throw KeyUnavailableException("Encrypted database exists without its Keystore-wrapped passphrase.")
    }
    val key = KeyGenerator.getInstance("AES", "AndroidKeyStore").apply {
        init(
            KeyGenParameterSpec.Builder(
                keyAlias,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setKeySize(256)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .build()
        )
    }.generateKey()
    val secret = ByteArray(32).also { SecureRandom().nextBytes(it) }
    cipher.init(Cipher.ENCRYPT_MODE, key)
    val wrapped = cipher.iv + cipher.doFinal(secret)
    val output = file.startWrite()
    try {
        output.write(wrapped)
        file.finishWrite(output)
    } catch (e: Exception) {
        file.failWrite(output)
        throw e
    }
    return secret
}

@Database(
    entities = [Draft::class, Snapshot::class, Pending::class, Receipt::class, Connection::class],
    version = 1,
)
abstract class Vault : RoomDatabase() {
    abstract fun records(): Records

    suspend fun confirmWithHook(
        form: String,
        row: Snapshot,
        beforeEnqueue: () -> Unit = {},
    ) {
        withTransaction {
            val dao = records()
            check(dao.clear(form) == 1)
            dao.snapshot(row)
            beforeEnqueue()
            dao.enqueue(Pending(row.id))
        }
    }

    companion object {
        @Volatile
        private var instance: Vault? = null

        @Synchronized
        fun open(context: Context): Vault = instance ?: run {
            System.loadLibrary("sqlcipher")
            val app = context.applicationContext
            val passphrase = databaseKey(app)
            val vault = Room.databaseBuilder(app, Vault::class.java, DB_NAME)
                .openHelperFactory(SupportOpenHelperFactory(passphrase))
                .build()
            try {
                vault.openHelper.writableDatabase
            } catch (exc: Exception) {
                vault.close()
                throw KeyUnavailableException("Encrypted database could not be opened.", exc)
            }
            instance = vault
            vault
        }

        internal fun openWithPassphrase(
            context: Context,
            dbName: String,
            passphrase: ByteArray,
        ): Vault {
            System.loadLibrary("sqlcipher")
            val vault = Room.databaseBuilder(context.applicationContext, Vault::class.java, dbName)
                .openHelperFactory(SupportOpenHelperFactory(passphrase))
                .build()
            vault.openHelper.writableDatabase
            return vault
        }

        @Synchronized
        fun resetStorage(context: Context) {
            val app = context.applicationContext
            instance?.close()
            instance = null
            app.deleteDatabase(DB_NAME)
            File(app.noBackupFilesDir, WRAPPED_KEY_FILE).delete()
            runCatching {
                val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
                if (store.containsAlias(KEY_ALIAS)) store.deleteEntry(KEY_ALIAS)
            }
        }
    }
}
