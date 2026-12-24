package org.janavani

import android.app.Application
import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

class FormsViewModel(app: Application) : AndroidViewModel(app) {
    private lateinit var dao: Records
    private val saves = Channel<suspend () -> Unit>(Channel.UNLIMITED)

    private suspend fun awaitWrites() {
        val done = CompletableDeferred<Unit>()
        saves.send { done.complete(Unit) }
        done.await()
    }

    var forms by mutableStateOf(emptyList<Form>())
    var drafts by mutableStateOf(emptyList<Draft>())
    var queue by mutableStateOf(emptyList<Pending>())
    var receiptsList by mutableStateOf(emptyList<Receipt>())
    var sent by mutableIntStateOf(0)
    var configured by mutableStateOf(false)
    var serverBase by mutableStateOf(if (BuildConfig.DEBUG) "http://10.0.2.2:8000" else "")
    var error by mutableStateOf(false)
    var keyError by mutableStateOf<String?>(null)
    var notice by mutableStateOf<String?>(null)
    var busy by mutableStateOf(false)
    var uiKannada by mutableStateOf(false)
    var isOnline by mutableStateOf(checkOnline(app))
    var capabilities by mutableStateOf(VoiceCapabilities())

    var active by mutableStateOf<Form?>(null)
    var confirmed by mutableStateOf(emptyMap<String, String>())
    var flags by mutableStateOf(emptySet<String>())
    var input by mutableStateOf("")
    var proposed by mutableStateOf(false)
    var translated by mutableStateOf(false)
    var heard by mutableStateOf(false)
    var simulated by mutableStateOf(false)
    private var suggestedUnit: String? = null

    val current: Field? get() = active?.fields?.firstOrNull { it.key !in confirmed }

    private val connectivityManager =
        app.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
    private val networkCallback = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(network: Network) {
            isOnline = checkOnline(app)
        }

        override fun onLost(network: Network) {
            isOnline = checkOnline(app)
        }

        override fun onCapabilitiesChanged(network: Network, networkCapabilities: NetworkCapabilities) {
            isOnline = checkOnline(app)
        }
    }

    init {
        runCatching { connectivityManager.registerDefaultNetworkCallback(networkCallback) }
        loadWorkspace(app)
    }

    override fun onCleared() {
        super.onCleared()
        runCatching { connectivityManager.unregisterNetworkCallback(networkCallback) }
    }

    private fun checkOnline(context: Context): Boolean {
        val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val network = cm.activeNetwork ?: return false
        val caps = cm.getNetworkCapabilities(network) ?: return false
        return caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
    }

    private fun loadWorkspace(app: Application) {
        viewModelScope.launch {
            try {
                dao = withContext(Dispatchers.IO) { Vault.open(app).records() }
                val conn = withContext(Dispatchers.IO) { dao.connection() }
                configured = conn != null
                if (conn != null) serverBase = conn.base
                val available = app.assets.list("").orEmpty().filter { it.endsWith(".schema.json") }.sorted()
                forms = available.map { file ->
                    Form(JSONObject(app.assets.open(file).bufferedReader().use { it.readText() }))
                }.sortedBy { it.title }
                scheduleSync(app, true)
                refreshCapabilities(false)
                launch { dao.drafts().collect { drafts = it } }
                launch { dao.observe().collect { queue = it } }
                launch {
                    dao.receipts().collect {
                        receiptsList = it
                        sent = it.size
                    }
                }
                for (write in saves) write()
            } catch (exc: KeyUnavailableException) {
                keyError = exc.message ?: "Encrypted storage key is unavailable."
            } catch (_: Exception) {
                error = true
            }
        }
    }

    fun refreshCapabilities(ttsReady: Boolean) {
        val app = getApplication<Application>()
        viewModelScope.launch {
            val stt = android.os.Build.VERSION.SDK_INT >= 31 &&
                android.speech.SpeechRecognizer.isOnDeviceRecognitionAvailable(app)
            val mlKit = KannadaEnglish.isModelDownloaded()
            capabilities = capabilities.copy(
                onDeviceSttAvailable = stt,
                offlineKannadaTtsAvailable = ttsReady,
                mlKitModelDownloaded = mlKit,
            )
        }
    }

    fun draftCountFor(form: Form): Int {
        val raw = drafts.find { it.form == form.key }?.state ?: return 0
        return runCatching { JSONObject(raw).optJSONObject("values")?.length() ?: 0 }.getOrDefault(0)
    }

    fun select(form: Form) {
        val state = JSONObject(drafts.find { it.form == form.key }?.state ?: "{}")
        val values = state.optJSONObject("values") ?: JSONObject()
        confirmed = values.keys().asSequence().associateWith { values.getString(it) }
        flags = state.optJSONArray("flags")?.let { a -> List(a.length()) { a.getString(it) }.toSet() }.orEmpty()
        input = state.optString("input")
        heard = state.optBoolean("heard")
        translated = state.optBoolean("translated")
        simulated = state.optBoolean("simulated")
        proposed = false
        suggestedUnit = null
        notice = null
        active = form
    }

    fun closeActiveForm() {
        if (active != null) save()
        active = null
        proposed = false
        notice = null
    }

    private fun draft(): Draft {
        val state = JSONObject()
            .put("values", JSONObject(confirmed))
            .put("input", input)
            .put("flags", JSONArray(flags.toList()))
            .put("heard", heard)
            .put("translated", translated)
            .put("simulated", simulated)
        return Draft(checkNotNull(active).key, state.toString())
    }

    private fun save() {
        if (!::dao.isInitialized || active == null) return
        val d = draft()
        drafts = drafts.filterNot { it.form == d.form } + d
        saves.trySend { dao.save(d) }
    }

    fun change(value: String, voice: Boolean = false, isSimulated: Boolean = false) {
        input = value.take(500)
        heard = voice
        simulated = isSimulated
        proposed = false
        translated = false
        suggestedUnit = null
        notice = null
        save()
    }

    fun propose(onFailure: (String) -> Unit) {
        val field = current ?: return
        val form = active ?: return
        if (input.isBlank()) {
            onFailure(
                if (uiKannada) "ದಯವಿಟ್ಟು ಉತ್ತರವನ್ನು ನಮೂದಿಸಿ ಅಥವಾ ಧ್ವನಿಯಲ್ಲಿ ಹೇಳಿ."
                else "Please enter or speak an answer before checking."
            )
            return
        }
        busy = true
        notice = null
        viewModelScope.launch {
            try {
                val unitAliases = if (field.unit.isNotBlank()) {
                    form.field(field.unit)?.displayAliases.orEmpty()
                } else {
                    emptyMap()
                }
                val (value, viaModel, unitHint) = withContext(Dispatchers.Default) {
                    KannadaEnglish.normalize(field, input, unitAliases)
                }
                if (field.valid(value)) {
                    input = value
                    translated = translated || viaModel
                    suggestedUnit = unitHint
                    proposed = true
                    save()
                } else {
                    onFailure(
                        if (uiKannada) "ಮೌಲ್ಯವು ಕ್ಷೇತ್ರದ ನಿಯಮಗಳಿಗೆ ಹೊಂದಿಕೆಯಾಗುತ್ತಿಲ್ಲ. ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ."
                        else "Value does not match required format or bounds for ${field.label}."
                    )
                }
            } catch (exc: IllegalStateException) {
                onFailure(
                    exc.message ?: "Offline translation model unavailable; choose a listed option or type English."
                )
            } catch (_: Exception) {
                onFailure(
                    if (uiKannada) "ಅನುವಾದ ವಿಫಲವಾಗಿದೆ. ಇಂಗ್ಲಿಷ್‌ನಲ್ಲಿ ನಮೂದಿಸಿ."
                    else "Could not process answer. Use a listed option or enter English manually."
                )
            } finally {
                busy = false
            }
        }
    }

    fun confirm() {
        val field = current ?: return
        if (!proposed || !field.valid(input)) return
        val hint = suggestedUnit
        confirmed = confirmed + (field.key to input)
        if (heard || translated || simulated) flags = flags + field.key
        suggestedUnit = null
        val nextField = active?.fields?.firstOrNull { it.key !in confirmed }
        if (hint != null && nextField != null && nextField.key == field.unit && nextField.valid(hint)) {
            input = hint
            heard = false
            simulated = false
            translated = false
            proposed = true
            notice = if (uiKannada) {
                "ಅಳತೆ ಘಟಕ '$hint' ಸ್ವಯಂಚಾಲಿತವಾಗಿ ಆಯ್ಕೆಯಾಗಿದೆ — ದೃಢೀಕರಿಸಿ."
            } else {
                "Unit '$hint' extracted from previous answer — review and confirm."
            }
            save()
        } else {
            change("")
        }
    }

    fun rejectProposal() {
        proposed = false
        suggestedUnit = null
        notice = if (uiKannada) {
            "ಪ್ರಸ್ತಾವಿತ ಮೌಲ್ಯವನ್ನು ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ. ದಯವಿಟ್ಟು ಸರಿಪಡಿಸಿ."
        } else {
            "Proposal cleared. Please correct the value."
        }
        save()
    }

    fun edit(field: Field) {
        val previous = confirmed.getValue(field.key)
        confirmed = confirmed - field.key
        val flagged = field.key in flags
        flags = flags - field.key
        change(previous, voice = flagged, isSimulated = false)
    }

    fun submit() {
        val form = active ?: return
        if (busy || current != null) return
        busy = true
        viewModelScope.launch {
            try {
                val id = UUID.randomUUID().toString()
                val body = form.payload(id, confirmed, flags, finalConfirmed = true)
                // Serialize after all pending autosaves to prevent resurrecting a queued draft.
                save()
                awaitWrites()
                dao.confirm(form.key, Snapshot(id, body))
                drafts = drafts.filterNot { it.form == form.key }
                active = null
                confirmed = emptyMap()
                flags = emptySet()
                input = ""
                proposed = false
                notice = if (uiKannada) {
                    "ಅರ್ಜಿಯನ್ನು ಎನ್‌ಕ್ರಿಪ್ಟ್ ಮಾಡಿದ ಕ್ಯೂಗೆ ಸೇರಿಸಲಾಗಿದೆ."
                } else {
                    "Application encrypted and queued for sync ($id)."
                }
                scheduleSync(getApplication())
            } catch (_: Exception) {
                error = true
            } finally {
                busy = false
            }
        }
    }

    fun configureToken(base: String, token: String, onDone: (String?) -> Unit = {}) {
        val clean = base.trim().trimEnd('/')
        if (!allowedServer(clean) || token.isBlank()) {
            onDone("Enter a valid HTTPS server URL (or local debug URL) and non-empty token.")
            return
        }
        viewModelScope.launch {
            try {
                dao.configure(Connection(base = clean, token = token.trim()))
                dao.resumeAuth()
                serverBase = clean
                configured = true
                scheduleSync(getApplication())
                onDone(null)
            } catch (exc: Exception) {
                onDone(exc.message ?: "Could not save server configuration.")
            }
        }
    }

    fun loginAndConfigure(base: String, username: String, password: String, onDone: (String?) -> Unit) {
        val clean = base.trim().trimEnd('/')
        if (!allowedServer(clean) || username.isBlank() || password.isBlank()) {
            onDone("Provide valid server URL, username, and password.")
            return
        }
        busy = true
        viewModelScope.launch {
            try {
                val token = withContext(Dispatchers.IO) { loginServer(clean, username, password) }
                dao.configure(Connection(base = clean, token = token))
                dao.resumeAuth()
                serverBase = clean
                configured = true
                scheduleSync(getApplication())
                onDone(null)
            } catch (exc: Exception) {
                onDone(exc.message ?: "Sign-in failed.")
            } finally {
                busy = false
            }
        }
    }

    fun retrySyncNow() {
        viewModelScope.launch {
            runCatching { dao.resumeAuth() }
            scheduleSync(getApplication())
            notice = if (uiKannada) "ಸಿಂಕ್ ವಿನಂತಿಸಲಾಗಿದೆ." else "Sync triggered."
        }
    }

    fun retryPending(id: String) {
        viewModelScope.launch {
            runCatching {
                dao.requeue(id)
                scheduleSync(getApplication())
            }
        }
    }

    fun provisionOfflineTranslation(onDone: (String?) -> Unit) {
        busy = true
        viewModelScope.launch {
            try {
                KannadaEnglish.provision()
                refreshCapabilities(capabilities.offlineKannadaTtsAvailable)
                onDone(null)
            } catch (exc: Exception) {
                onDone(exc.message ?: "Model download failed. Check internet connection.")
            } finally {
                busy = false
            }
        }
    }

    fun resetVaultAfterKeyLoss() {
        val app = getApplication<Application>()
        viewModelScope.launch {
            withContext(Dispatchers.IO) { Vault.resetStorage(app) }
            keyError = null
            error = false
            configured = false
            drafts = emptyList()
            queue = emptyList()
            receiptsList = emptyList()
            sent = 0
            loadWorkspace(app)
        }
    }
}
