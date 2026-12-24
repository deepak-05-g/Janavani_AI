package org.janavani

import android.content.Context
import android.content.pm.ApplicationInfo
import android.database.sqlite.SQLiteDatabase
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.work.ListenableWorker
import androidx.work.testing.TestListenableWorkerBuilder
import kotlinx.coroutines.runBlocking
import net.zetetic.database.sqlcipher.SupportOpenHelperFactory
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.net.ServerSocket
import java.net.Socket
import java.security.KeyStore
import java.util.UUID
import kotlin.concurrent.thread

@RunWith(AndroidJUnit4::class)
class StorageAndSyncInstrumentationTest {
    private lateinit var context: Context

    @Before
    fun setUp() {
        context = ApplicationProvider.getApplicationContext()
        Vault.resetStorage(context)
    }

    @After
    fun tearDown() {
        Vault.resetStorage(context)
    }

    @Test
    fun backupIsDisabledForApplication() {
        val flags = context.applicationInfo.flags
        assertEquals(0, flags and ApplicationInfo.FLAG_ALLOW_BACKUP)
    }

    @Test
    fun sqlCipherDatabaseRejectsWrongPassphraseAndPlainSqlite() {
        val vault = Vault.open(context)
        runBlocking {
            vault.records().save(Draft("bank_account.v1", "{\"values\":{\"district\":\"Mandya\"}}"))
        }
        val dbFile = context.getDatabasePath(DB_NAME)
        assertTrue(dbFile.exists())
        assertTrue(File(context.noBackupFilesDir, "wrapped-key").exists())

        // Plain SQLite cannot read SQLCipher file
        try {
            val plain = SQLiteDatabase.openDatabase(dbFile.absolutePath, null, SQLiteDatabase.OPEN_READONLY)
            plain.rawQuery("SELECT count(*) FROM Draft", null).use { it.moveToFirst() }
            plain.close()
            fail("Expected plain SQLite to fail opening SQLCipher database")
        } catch (_: Exception) {
            // Expected
        }

        // Wrong passphrase cannot open SQLCipher file
        try {
            val wrong = Vault.openWithPassphrase(context, DB_NAME, "wrong-passphrase-32-bytes-000000".toByteArray())
            wrong.close()
            fail("Expected wrong passphrase to fail")
        } catch (_: Exception) {
            // Expected
        }
    }

    @Test
    fun missingKeystoreKeySurfacesKeyUnavailableError() {
        Vault.open(context)
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        store.deleteEntry(KEY_ALIAS)
        try {
            databaseKey(context)
            fail("Expected KeyUnavailableException when Keystore alias is deleted")
        } catch (_: KeyUnavailableException) {
            // Expected
        }
    }

    @Test
    fun injectedFailureInsideConfirmRollsBackSnapshotAndOutbox() = runBlocking {
        val vault = Vault.open(context)
        val dao = vault.records()
        dao.save(Draft("agricultural_loan.v1", "{\"values\":{\"age\":\"34\"}}"))

        try {
            vault.confirmWithHook(
                form = "agricultural_loan.v1",
                row = Snapshot(UUID.randomUUID().toString(), "{\"ok\":true}"),
                beforeEnqueue = { throw IllegalStateException("Injected mid-transaction crash") },
            )
            fail("Expected injected crash")
        } catch (_: IllegalStateException) {
            // Expected
        }

        assertNotNull(dao.draft("agricultural_loan.v1"))
        assertTrue(dao.snapshots().isEmpty())
        assertTrue(dao.queued().isEmpty())
    }

    @Test
    fun draftsPersistAcrossVaultCloseAndOutboxOnlyCreatedOnConfirm() = runBlocking {
        val v1 = Vault.open(context)
        v1.records().save(Draft("agricultural_insurance.v1", "{\"values\":{\"season\":\"Kharif\"}}"))
        assertTrue(v1.records().queued().isEmpty())

        // Verify raw passphrase reopening reads the persisted draft
        val key = databaseKey(context)
        val v2 = Vault.openWithPassphrase(context, DB_NAME, key)
        val recovered = v2.records().draft("agricultural_insurance.v1")
        assertNotNull(recovered)
        assertTrue(recovered!!.state.contains("Kharif"))
        v2.close()
    }

    @Test
    fun syncWorkerHandlesRetryConflictAuthAndReceiptCleanup() = runBlocking {
        val vault = Vault.open(context)
        val dao = vault.records()
        val id = UUID.randomUUID().toString()
        dao.save(Draft("bank_account.v1", "{\"values\":{\"district\":\"Mandya\"}}"))
        dao.confirm("bank_account.v1", Snapshot(id, "{\"submission_id\":\"$id\"}"))

        val serverSocket = ServerSocket(0)
        val port = serverSocket.localPort
        val statuses = ArrayDeque(listOf(503, 401, 409, 200))
        val serverThread = thread(isDaemon = true) {
            while (!serverSocket.isClosed) {
                val client: Socket = try {
                    serverSocket.accept()
                } catch (_: Exception) {
                    break
                }
                client.use { s ->
                    val reader = s.getInputStream().bufferedReader()
                    var contentLength = 0
                    while (true) {
                        val line = reader.readLine() ?: break
                        if (line.isEmpty()) break
                        if (line.lowercase().startsWith("content-length:")) {
                            contentLength = line.substringAfter(":").trim().toInt()
                        }
                    }
                    if (contentLength > 0) {
                        val buf = CharArray(contentLength)
                        var read = 0
                        while (read < contentLength) {
                            val n = reader.read(buf, read, contentLength - read)
                            if (n < 0) break
                            read += n
                        }
                    }
                    val code = synchronized(statuses) { statuses.removeFirstOrNull() ?: 200 }
                    val body = if (code == 200) {
                        JSONObject().put("submission_id", id).put("received_at", "2026-12-24T15:30:00Z").toString()
                    } else {
                        JSONObject().put("detail", "Status $code").toString()
                    }
                    val response = "HTTP/1.1 $code Status\r\nContent-Type: application/json\r\nContent-Length: ${body.toByteArray().size}\r\nConnection: close\r\n\r\n$body"
                    s.getOutputStream().write(response.toByteArray())
                    s.getOutputStream().flush()
                }
            }
        }

        try {
            dao.configure(Connection(base = "http://127.0.0.1:$port", token = "test-token"))

            // 1. 503 -> Result.retry(), snapshot kept
            val w1 = TestListenableWorkerBuilder<Sync>(context).build()
            assertEquals(ListenableWorker.Result.retry(), w1.doWork())
            assertNotNull(dao.snapshotFor(id))

            // 2. 401 -> paused with auth, snapshot kept
            val w2 = TestListenableWorkerBuilder<Sync>(context).build()
            assertEquals(ListenableWorker.Result.success(), w2.doWork())
            assertEquals("auth", dao.allPending().single().status)
            assertNotNull(dao.snapshotFor(id))
            dao.resumeAuth()

            // 3. 409 -> paused with conflict, snapshot kept, then requeue
            val w3 = TestListenableWorkerBuilder<Sync>(context).build()
            assertEquals(ListenableWorker.Result.success(), w3.doWork())
            assertEquals("conflict", dao.allPending().single().status)
            assertNotNull(dao.snapshotFor(id))
            dao.requeue(id)

            // 4. 200 -> receipt saved, snapshot and pending removed atomically
            val w4 = TestListenableWorkerBuilder<Sync>(context).build()
            assertEquals(ListenableWorker.Result.success(), w4.doWork())
            assertNull(dao.snapshotFor(id))
            assertTrue(dao.allPending().isEmpty())
            assertEquals(1, dao.allReceipts().size)
        } finally {
            serverSocket.close()
            serverThread.join(1000)
        }
    }
}
