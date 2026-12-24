package org.janavani

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.net.ServerSocket
import kotlin.concurrent.thread

class SyncTest {
    @Test
    fun allowedServerEnforcesHttpsExceptLocalDebug() {
        assertTrue(allowedServer("https://api.janavani.example"))
        assertFalse(allowedServer("http://api.janavani.example"))
        assertEquals(BuildConfig.DEBUG, allowedServer("http://10.0.2.2:8000"))
        assertEquals(BuildConfig.DEBUG, allowedServer("http://127.0.0.1:8000/"))
        assertFalse(allowedServer("https://user@api.janavani.example"))
        assertFalse(allowedServer("https://api.janavani.example?x=1"))
    }

    @Test
    fun outcomeMapsHttpStatusCodes() {
        assertEquals("received", outcome(200))
        assertEquals("received", outcome(201))
        assertEquals("auth", outcome(401))
        assertEquals("auth", outcome(403))
        assertEquals("retry", outcome(408))
        assertEquals("retry", outcome(429))
        assertEquals("retry", outcome(503))
        assertEquals("conflict", outcome(409))
        assertEquals("rejected", outcome(422))
    }

    @Test
    fun uploadAndLoginRoundTripWithLocalHttpServer() {
        val server = ServerSocket(0)
        var lastIdempotencyKey: String? = null
        val statuses = ArrayDeque(listOf(200, 200, 409))
        val worker = thread(isDaemon = true) {
            while (!server.isClosed) {
                val client = try {
                    server.accept()
                } catch (_: Exception) {
                    break
                }
                client.use { s ->
                    val reader = s.getInputStream().bufferedReader()
                    val requestLine = reader.readLine() ?: return@use
                    var contentLength = 0
                    while (true) {
                        val line = reader.readLine() ?: break
                        if (line.isEmpty()) break
                        val lower = line.lowercase()
                        if (lower.startsWith("content-length:")) {
                            contentLength = line.substringAfter(":").trim().toInt()
                        } else if (lower.startsWith("idempotency-key:")) {
                            lastIdempotencyKey = line.substringAfter(":").trim()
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
                    val body = when {
                        requestLine.contains("/v1/auth/login") ->
                            JSONObject().put("access_token", "demo-token-123").toString()
                        code == 200 ->
                            JSONObject()
                                .put("submission_id", lastIdempotencyKey)
                                .put("received_at", "2026-12-24T15:00:00Z")
                                .toString()
                        else ->
                            JSONObject().put("detail", "Conflict detected").toString()
                    }
                    val bytes = body.toByteArray()
                    val resp = "HTTP/1.1 $code OK\r\nContent-Type: application/json\r\nContent-Length: ${bytes.size}\r\nConnection: close\r\n\r\n$body"
                    s.getOutputStream().write(resp.toByteArray())
                    s.getOutputStream().flush()
                }
            }
        }
        try {
            val base = "http://127.0.0.1:${server.localPort}/"
            val token = loginServer(base, "submitter", "secret")
            assertEquals("demo-token-123", token)

            val conn = Connection(base = base, token = token)
            val snap = Snapshot("00000000-0000-4000-8000-000000000001", "{\"ok\":true}")
            val ok = upload(conn, snap)
            assertEquals("received", ok.status)
            assertNotNull(ok.receipt)
            assertEquals("00000000-0000-4000-8000-000000000001", lastIdempotencyKey)

            val conflict = upload(conn, snap)
            assertEquals("conflict", conflict.status)
            assertNull(conflict.receipt)
        } finally {
            server.close()
            worker.join(1000)
        }
    }
}
