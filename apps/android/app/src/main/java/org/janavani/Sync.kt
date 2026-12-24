package org.janavani

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.time.OffsetDateTime
import java.util.concurrent.TimeUnit

fun allowedServer(base: String): Boolean = runCatching {
    val clean = base.trim().trimEnd('/')
    val uri = URI(clean)
    !uri.host.isNullOrBlank() &&
        uri.userInfo == null &&
        uri.query == null &&
        uri.fragment == null &&
        (uri.scheme == "https" || (BuildConfig.DEBUG && uri.scheme == "http" &&
            uri.host in listOf("127.0.0.1", "10.0.2.2", "localhost")))
}.getOrDefault(false)

internal fun outcome(code: Int): String = when (code) {
    200, 201 -> "received"
    401, 403 -> "auth"
    408, 425, 429, in 500..599 -> "retry"
    409 -> "conflict"
    else -> "rejected"
}

internal data class UploadResult(
    val status: String,
    val receipt: Receipt? = null,
    val detail: String = "",
)

internal fun loginServer(base: String, username: String, password: String): String {
    val cleanBase = base.trim().trimEnd('/')
    require(allowedServer(cleanBase)) { "Server URL must use HTTPS (or local debug host)." }
    val url = URI("$cleanBase/v1/auth/login").toURL()
    val client = url.openConnection() as HttpURLConnection
    try {
        client.instanceFollowRedirects = false
        client.requestMethod = "POST"
        client.setRequestProperty("Content-Type", "application/json")
        client.connectTimeout = 10_000
        client.readTimeout = 15_000
        client.doOutput = true
        val body = JSONObject().put("username", username.trim()).put("password", password).toString()
        client.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
        val code = client.responseCode
        val stream = if (code in 200..299) client.inputStream else client.errorStream
        val text = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
        if (code !in 200..299) {
            throw IOException("Login failed (HTTP $code).")
        }
        val json = JSONObject(text)
        return json.getString("access_token")
    } finally {
        client.disconnect()
    }
}

internal fun upload(settings: Connection, row: Snapshot): UploadResult {
    val cleanBase = settings.base.trim().trimEnd('/')
    require(allowedServer(cleanBase)) { "Disallowed server URL." }
    val url = URI("$cleanBase/v1/submissions").toURL()
    val client = url.openConnection() as HttpURLConnection
    try {
        client.instanceFollowRedirects = false
        client.requestMethod = "POST"
        client.setRequestProperty("Content-Type", "application/json")
        client.setRequestProperty("Authorization", "Bearer ${settings.token}")
        client.setRequestProperty("Idempotency-Key", row.id)
        client.connectTimeout = 10_000
        client.readTimeout = 15_000
        client.doOutput = true
        client.outputStream.use { it.write(row.body.toByteArray(Charsets.UTF_8)) }
        val code = client.responseCode
        val status = outcome(code)
        if (status != "received") {
            val errSnippet = runCatching {
                client.errorStream?.bufferedReader()?.use { it.readText() }
                    ?.let { raw -> JSONObject(raw).optString("detail", "") }
                    .orEmpty()
            }.getOrDefault("")
            val detail = if (errSnippet.isNotBlank()) "HTTP $code: $errSnippet" else "HTTP $code"
            return UploadResult(status = status, detail = detail)
        }
        val json = JSONObject(client.inputStream.bufferedReader().use { it.readText() })
        val received = json.getString("received_at")
        if (json.getString("submission_id") != row.id || received.isBlank()) {
            return UploadResult(status = "retry", detail = "Invalid server receipt")
        }
        OffsetDateTime.parse(received)
        return UploadResult(status = status, receipt = Receipt(row.id, received))
    } finally {
        client.disconnect()
    }
}

class Sync(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result = withContext(Dispatchers.IO) {
        try {
            val dao = Vault.open(applicationContext).records()
            val settings = dao.connection() ?: return@withContext Result.success()
            var retry = false
            for (pending in dao.queued()) {
                val row = dao.snapshotFor(pending.id) ?: continue
                try {
                    val outcome = upload(settings, row)
                    when {
                        outcome.receipt != null -> dao.acknowledge(outcome.receipt)
                        outcome.status == "retry" -> {
                            dao.updatePending(row.id, "queued", outcome.detail)
                            retry = true
                        }
                        else -> dao.updatePending(row.id, outcome.status, outcome.detail)
                    }
                } catch (e: IOException) {
                    dao.updatePending(row.id, "queued", e.message ?: "Network error")
                    retry = true
                }
            }
            if (retry) Result.retry() else Result.success()
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            Result.retry()
        }
    }
}

class Reconcile(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        scheduleSync(applicationContext)
        return Result.success()
    }
}

fun scheduleSync(context: Context, periodic: Boolean = false) {
    val manager = WorkManager.getInstance(context)
    val network = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()
    val request = OneTimeWorkRequestBuilder<Sync>()
        .setConstraints(network)
        .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
        .build()
    manager.enqueueUniqueWork("send", ExistingWorkPolicy.APPEND_OR_REPLACE, request)
    if (periodic) {
        manager.enqueueUniquePeriodicWork(
            "recover",
            ExistingPeriodicWorkPolicy.KEEP,
            PeriodicWorkRequestBuilder<Reconcile>(15, TimeUnit.MINUTES)
                .setConstraints(network)
                .build(),
        )
    }
}
