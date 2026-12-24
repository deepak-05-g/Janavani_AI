package org.janavani

import android.Manifest
import android.content.pm.PackageManager
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.CloudDone
import androidx.compose.material.icons.filled.CloudOff
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat

private val JanavaniColors = lightColorScheme(
    primary = Color(0xFF1B5E20),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFC8E6C9),
    onPrimaryContainer = Color(0xFF0A2E0D),
    secondary = Color(0xFF0D47A1),
    secondaryContainer = Color(0xFFD6E4FF),
    surface = Color(0xFFFAFBF9),
    background = Color(0xFFF3F6F2),
)

class MainActivity : ComponentActivity() {
    private val vm: FormsViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(colorScheme = JanavaniColors) {
                JanavaniApp(vm)
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun JanavaniApp(vm: FormsViewModel) {
    val context = LocalContext.current
    val voice = remember(context) {
        KannadaVoice(context) { ttsReady -> vm.refreshCapabilities(ttsReady) }
    }
    DisposableEffect(voice) {
        onDispose { voice.close() }
    }

    var showSettings by remember { mutableStateOf(false) }
    var listening by remember { mutableStateOf(false) }
    var voiceFeedback by remember { mutableStateOf<String?>(null) }

    val activeForm = vm.active
    BackHandler(enabled = activeForm != null) {
        voice.cancel()
        listening = false
        vm.closeActiveForm()
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text(
                            if (vm.uiKannada) "ಜನವಾಣಿ ಎಐ" else "Janavani AI",
                            fontWeight = FontWeight.Bold,
                        )
                        Text(
                            if (vm.uiKannada) "ಆಫ್‌ಲೈನ್ ಕನ್ನಡ ಧ್ವನಿ ಅರ್ಜಿ" else "Offline Kannada Voice Forms",
                            style = MaterialTheme.typography.labelSmall,
                        )
                    }
                },
                navigationIcon = {
                    if (activeForm != null) {
                        IconButton(
                            onClick = {
                                voice.cancel()
                                listening = false
                                vm.closeActiveForm()
                            },
                            modifier = Modifier.testTag("back_to_forms"),
                        ) {
                            Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back to forms")
                        }
                    }
                },
                actions = {
                    Surface(
                        color = if (vm.isOnline) Color(0xFFE8F5E9) else Color(0xFFFFF3E0),
                        shape = MaterialTheme.shapes.small,
                        modifier = Modifier.padding(end = 4.dp),
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                        ) {
                            Icon(
                                if (vm.isOnline) Icons.Default.CloudDone else Icons.Default.CloudOff,
                                contentDescription = if (vm.isOnline) "Online" else "Offline",
                                tint = if (vm.isOnline) Color(0xFF1B5E20) else Color(0xFFE65100),
                                modifier = Modifier.size(16.dp),
                            )
                            Spacer(Modifier.width(4.dp))
                            Text(
                                if (vm.isOnline) (if (vm.uiKannada) "ಆನ್‌ಲೈನ್" else "Online")
                                else (if (vm.uiKannada) "ಆಫ್‌ಲೈನ್" else "Offline"),
                                style = MaterialTheme.typography.labelSmall,
                                color = if (vm.isOnline) Color(0xFF1B5E20) else Color(0xFFE65100),
                            )
                        }
                    }
                    TextButton(
                        onClick = { vm.uiKannada = !vm.uiKannada },
                        modifier = Modifier.testTag("toggle_language"),
                    ) {
                        Text(if (vm.uiKannada) "EN" else "ಕನ್ನಡ")
                    }
                    IconButton(
                        onClick = { showSettings = true },
                        modifier = Modifier.testTag("open_settings"),
                    ) {
                        Icon(Icons.Default.Settings, contentDescription = "Sync and model settings")
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.surface),
            )
        }
    ) { padding ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
        ) {
            when {
                vm.keyError != null -> KeyUnavailableScreen(
                    message = vm.keyError.orEmpty(),
                    uiKannada = vm.uiKannada,
                    onReset = { vm.resetVaultAfterKeyLoss() },
                )
                vm.error -> ErrorRecoveryScreen(vm.uiKannada)
                activeForm == null -> FormHomeScreen(
                    vm = vm,
                    onOpenSettings = { showSettings = true },
                )
                else -> ActiveFormScreen(
                    vm = vm,
                    form = activeForm,
                    voice = voice,
                    listening = listening,
                    voiceFeedback = voiceFeedback,
                    onSetListening = { listening = it },
                    onSetVoiceFeedback = { voiceFeedback = it },
                )
            }
        }
    }

    if (showSettings) {
        SyncAndModelDialog(
            vm = vm,
            onDismiss = { showSettings = false },
        )
    }
}

@Composable
private fun KeyUnavailableScreen(
    message: String,
    uiKannada: Boolean,
    onReset: () -> Unit,
) {
    var confirmReset by remember { mutableStateOf(false) }
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Icon(Icons.Default.Lock, contentDescription = null, tint = MaterialTheme.colorScheme.error, modifier = Modifier.size(48.dp))
        Spacer(Modifier.height(12.dp))
        Text(
            if (uiKannada) "ಎನ್‌ಕ್ರಿಪ್ಟ್ ಮಾಡಿದ ಸಂಗ್ರಹಣೆ ಲಭ್ಯವಿಲ್ಲ" else "Encrypted Storage Key Unavailable",
            style = MaterialTheme.typography.titleLarge,
            fontWeight = FontWeight.Bold,
        )
        Spacer(Modifier.height(8.dp))
        Text(message, style = MaterialTheme.typography.bodyMedium)
        Spacer(Modifier.height(16.dp))
        Button(
            onClick = { confirmReset = true },
            colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error),
        ) {
            Text(if (uiKannada) "ಸಂಗ್ರಹಣೆಯನ್ನು ಮರುಹೊಂದಿಸಿ" else "Reset Encrypted Vault")
        }
    }
    if (confirmReset) {
        AlertDialog(
            onDismissRequest = { confirmReset = false },
            title = { Text("Reset encrypted vault?") },
            text = { Text("This deletes unreadable encrypted drafts and outbox rows and generates a new Keystore key.") },
            confirmButton = {
                Button(onClick = { confirmReset = false; onReset() }) { Text("Confirm Reset") }
            },
            dismissButton = {
                TextButton(onClick = { confirmReset = false }) { Text("Cancel") }
            },
        )
    }
}

@Composable
private fun ErrorRecoveryScreen(uiKannada: Boolean) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Icon(Icons.Default.Warning, contentDescription = null, tint = MaterialTheme.colorScheme.error, modifier = Modifier.size(48.dp))
        Spacer(Modifier.height(12.dp))
        Text(
            if (uiKannada) "ತಾಂತ್ರಿಕ ದೋಷ ಉಂಟಾಗಿದೆ" else "Unexpected Application Error",
            style = MaterialTheme.typography.titleLarge,
            fontWeight = FontWeight.Bold,
        )
        Spacer(Modifier.height(8.dp))
        Text("Restart the app or check local encrypted storage.")
    }
}

@Composable
private fun FormHomeScreen(
    vm: FormsViewModel,
    onOpenSettings: () -> Unit,
) {
    val scroll = rememberScrollState()
    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(scroll)
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Card(
            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer),
        ) {
            Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(
                    if (vm.uiKannada) "ಕಾಲ್ಪನಿಕ ಡೆಮೊ · ಆಫ್‌ಲೈನ್ ಸುರಕ್ಷಿತ ಸಂಗ್ರಹಣೆ"
                    else "Fictional Demo Institution · Offline Encrypted Vault",
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.SemiBold,
                )
                Text(
                    if (vm.uiKannada) "ಎಲ್ಲಾ ಡ್ರಾಫ್ಟ್‌ಗಳು SQLCipher ಮತ್ತು Android Keystore ನಿಂದ ರಕ್ಷಿಸಲ್ಪಟ್ಟಿವೆ."
                    else "Drafts and queued forms stay encrypted with SQLCipher + Android Keystore. Works in airplane mode.",
                    style = MaterialTheme.typography.bodySmall,
                )
            }
        }

        vm.notice?.let { msg ->
            Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer)) {
                Text(msg, modifier = Modifier.padding(12.dp), style = MaterialTheme.typography.bodySmall)
            }
        }

        Card(border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
            Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    if (vm.uiKannada) "ಸಿಂಕ್ ಸ್ಥಿತಿ" else "Sync & Outbox Status",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                )
                Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                    Text("Queued: ${vm.queue.size}", style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
                    Text("Receipts: ${vm.sent}", style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    OutlinedButton(onClick = onOpenSettings, modifier = Modifier.weight(1f)) {
                        Text(if (vm.configured) "Server Ready" else "Configure Server")
                    }
                    FilledTonalButton(
                        onClick = { vm.retrySyncNow() },
                        enabled = vm.configured && vm.isOnline,
                        modifier = Modifier.weight(1f),
                    ) {
                        Icon(Icons.Default.Refresh, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(4.dp))
                        Text(if (vm.uiKannada) "ಸಿಂಕ್" else "Sync")
                    }
                }
                Text(
                    "Voice STT: ${if (vm.capabilities.onDeviceSttAvailable) "On-device Ready" else "Unavailable (Simulated/Manual active)"} · " +
                        "Kannada TTS: ${if (vm.capabilities.offlineKannadaTtsAvailable) "Offline Ready" else "Text Readback"} · " +
                        "ML Kit kn→en: ${if (vm.capabilities.mlKitModelDownloaded) "Downloaded" else "Aliases/Manual"}",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }

        Text(
            if (vm.uiKannada) "ಅರ್ಜಿ ನಮೂನೆಯನ್ನು ಆಯ್ಕೆಮಾಡಿ" else "Select an Application Form",
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.Bold,
        )

        if (vm.forms.isEmpty()) {
            CircularProgressIndicator(modifier = Modifier.align(Alignment.CenterHorizontally))
        } else {
            vm.forms.forEach { form ->
                val done = vm.draftCountFor(form)
                val total = form.fields.size
                Card(
                    modifier = Modifier
                        .fillMaxWidth()
                        .testTag("form_card_${form.id}"),
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                ) {
                    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(form.title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                                Text(
                                    "${form.id} · v${form.version} · $total fields",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                            if (done > 0) {
                                Surface(color = Color(0xFFFFF8E1), shape = MaterialTheme.shapes.small) {
                                    Text(
                                        "Draft $done/$total",
                                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                                        style = MaterialTheme.typography.labelSmall,
                                        color = Color(0xFFE65100),
                                    )
                                }
                            }
                        }
                        if (done > 0) {
                            LinearProgressIndicator(
                                progress = { done.toFloat() / total.toFloat() },
                                modifier = Modifier.fillMaxWidth(),
                            )
                        }
                        Button(
                            onClick = { vm.select(form) },
                            modifier = Modifier
                                .fillMaxWidth()
                                .testTag("open_form_${form.id}"),
                        ) {
                            Text(
                                when {
                                    done > 0 && vm.uiKannada -> "ಡ್ರಾಫ್ಟ್ ಮುಂದುವರಿಸಿ ($done/$total)"
                                    done > 0 -> "Resume Draft ($done/$total)"
                                    vm.uiKannada -> "ಅರ್ಜಿ ಪ್ರಾರಂಭಿಸಿ"
                                    else -> "Start Application"
                                }
                            )
                        }
                    }
                }
            }
        }

        if (vm.queue.isNotEmpty()) {
            Text("Outbox Queue", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Bold)
            vm.queue.forEach { item ->
                Card(border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(12.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text("ID: ${item.id.take(8)}…", fontWeight = FontWeight.Medium)
                            Text(
                                "Status: ${item.status} (attempts: ${item.attempts})${if (item.detail.isNotBlank()) " · ${item.detail}" else ""}",
                                style = MaterialTheme.typography.bodySmall,
                            )
                        }
                        if (item.status != "queued") {
                            TextButton(onClick = { vm.retryPending(item.id) }) { Text("Retry") }
                        }
                    }
                }
            }
        }

        if (vm.receiptsList.isNotEmpty()) {
            Text("Synced Receipts", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Bold)
            vm.receiptsList.forEach { receipt ->
                Card(colors = CardDefaults.cardColors(containerColor = Color(0xFFE8F5E9))) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(Icons.Default.CheckCircle, contentDescription = null, tint = Color(0xFF1B5E20))
                        Spacer(Modifier.width(8.dp))
                        Column {
                            Text("Submission ${receipt.id.take(8)}…", fontWeight = FontWeight.Medium)
                            Text("Received: ${receipt.received}", style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ActiveFormScreen(
    vm: FormsViewModel,
    form: Form,
    voice: KannadaVoice,
    listening: Boolean,
    voiceFeedback: String?,
    onSetListening: (Boolean) -> Unit,
    onSetVoiceFeedback: (String?) -> Unit,
) {
    val context = LocalContext.current
    val scroll = rememberScrollState()
    val currentField = vm.current
    val confirmedCount = vm.confirmed.size
    val totalCount = form.fields.size

    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            onSetListening(true)
            onSetVoiceFeedback(null)
            voice.listen { transcript ->
                onSetListening(false)
                if (transcript == null) {
                    onSetVoiceFeedback("On-device Kannada speech recognition did not return a clear transcript. Use manual entry or simulated sample.")
                } else if (vm.proposed) {
                    when (voiceDecision(transcript)) {
                        true -> vm.confirm()
                        false -> vm.rejectProposal()
                        null -> onSetVoiceFeedback("Heard '$transcript'. Say ಹೌದು (yes) or ಇಲ್ಲ (no), or tap Confirm/Correct.")
                    }
                } else {
                    vm.change(transcript, voice = true, isSimulated = false)
                }
            }
        } else {
            onSetVoiceFeedback("Microphone permission denied. Type the answer manually below.")
        }
    }

    fun triggerVoiceCapture() {
        val granted = ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED
        if (!granted) {
            permissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
            return
        }
        onSetListening(true)
        onSetVoiceFeedback(null)
        voice.listen { transcript ->
            onSetListening(false)
            if (transcript == null) {
                onSetVoiceFeedback("On-device Kannada STT unavailable or unclear. Use manual entry or [Simulated] demo phrase.")
            } else if (vm.proposed) {
                when (voiceDecision(transcript)) {
                    true -> vm.confirm()
                    false -> vm.rejectProposal()
                    null -> onSetVoiceFeedback("Heard '$transcript'. Say ಹೌದು or ಇಲ್ಲ, or use buttons.")
                }
            } else {
                vm.change(transcript, voice = true, isSimulated = false)
            }
        }
    }

    var showSubmitConfirm by remember { mutableStateOf(false) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(scroll)
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(form.title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
        LinearProgressIndicator(
            progress = { if (totalCount == 0) 0f else confirmedCount.toFloat() / totalCount.toFloat() },
            modifier = Modifier.fillMaxWidth(),
        )
        Text(
            if (vm.uiKannada) "$confirmedCount / $totalCount ಕ್ಷೇತ್ರಗಳು ದೃಢೀಕರಿಸಲ್ಪಟ್ಟಿವೆ"
            else "$confirmedCount of $totalCount fields confirmed",
            style = MaterialTheme.typography.bodySmall,
        )

        vm.notice?.let { msg ->
            Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer)) {
                Text(msg, modifier = Modifier.padding(10.dp), style = MaterialTheme.typography.bodySmall)
            }
        }
        voiceFeedback?.let { msg ->
            Card(colors = CardDefaults.cardColors(containerColor = Color(0xFFFFF3E0))) {
                Text(msg, modifier = Modifier.padding(10.dp), style = MaterialTheme.typography.bodySmall)
            }
        }

        if (currentField != null) {
            Card(
                modifier = Modifier.fillMaxWidth(),
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary),
            ) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        currentField.label,
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.primary,
                    )
                    Text(
                        currentField.prompt,
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.SemiBold,
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(
                            onClick = {
                                if (!voice.speak(currentField.prompt)) {
                                    onSetVoiceFeedback("Offline Kannada TTS voice is not installed on this device; read the Kannada prompt above.")
                                }
                            },
                        ) {
                            Icon(Icons.AutoMirrored.Filled.VolumeUp, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.width(4.dp))
                            Text(if (vm.uiKannada) "ಪ್ರಶ್ನೆ ಕೇಳಿ" else "Speak Prompt")
                        }
                        FilledTonalButton(
                            onClick = { triggerVoiceCapture() },
                            enabled = !listening && !vm.busy,
                            modifier = Modifier.testTag("mic_button"),
                        ) {
                            Icon(Icons.Default.Mic, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.width(4.dp))
                            Text(
                                when {
                                    listening -> "Listening..."
                                    vm.uiKannada -> "ಧ್ವನಿ ಉತ್ತರ"
                                    else -> "Speak Answer"
                                }
                            )
                        }
                    }

                    if (currentField.choices.isNotEmpty()) {
                        Text(
                            if (vm.uiKannada) "ಲಭ್ಯವಿರುವ ಆಯ್ಕೆಗಳು:" else "Quick Choices:",
                            style = MaterialTheme.typography.labelMedium,
                        )
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            currentField.choices.forEach { choice ->
                                FilterChip(
                                    selected = vm.input.equals(choice, ignoreCase = true),
                                    onClick = { vm.change(choice, voice = false, isSimulated = false) },
                                    label = { Text(choice) },
                                )
                            }
                        }
                    }

                    val samples = Form.sampleKannadaFor(currentField.key)
                    if (samples.isNotEmpty()) {
                        Text(
                            "[Simulated Speech Samples for Offline Demo]",
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            samples.forEach { sample ->
                                AssistChip(
                                    onClick = { vm.change(sample, voice = true, isSimulated = true) },
                                    label = { Text(sample) },
                                )
                            }
                        }
                    }

                    OutlinedTextField(
                        value = vm.input,
                        onValueChange = { vm.change(it, voice = false, isSimulated = false) },
                        label = { Text(if (vm.uiKannada) "ಉತ್ತರ (ಕನ್ನಡ ಅಥವಾ ಇಂಗ್ಲಿಷ್)" else "Answer (Kannada or English)") },
                        modifier = Modifier
                            .fillMaxWidth()
                            .testTag("field_input"),
                        singleLine = currentField.kind != "address" && currentField.kind != "text",
                    )

                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                        Button(
                            onClick = {
                                onSetVoiceFeedback(null)
                                vm.propose { errMsg -> onSetVoiceFeedback(errMsg) }
                            },
                            enabled = !vm.busy,
                            modifier = Modifier.testTag("propose_button"),
                        ) {
                            if (vm.busy) {
                                CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp, color = Color.White)
                                Spacer(Modifier.width(6.dp))
                            }
                            Text(if (vm.uiKannada) "ಪರಿಶೀಲಿಸಿ" else "Validate & Propose")
                        }
                    }

                    if (vm.proposed) {
                        HorizontalDivider()
                        Card(colors = CardDefaults.cardColors(containerColor = Color(0xFFE8F5E9))) {
                            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                Text(
                                    "Proposed English Value: ${currentField.display(vm.input)}",
                                    fontWeight = FontWeight.Bold,
                                    modifier = Modifier.testTag("proposed_value"),
                                )
                                val readbackText = currentField.readback(vm.input)
                                Text(
                                    "Kannada Read-back: $readbackText",
                                    style = MaterialTheme.typography.bodyMedium,
                                )
                                if (vm.simulated) {
                                    Text("[Simulated Speech Input Flagged]", style = MaterialTheme.typography.labelSmall, color = Color(0xFFE65100))
                                } else if (vm.heard || vm.translated) {
                                    Text("[Flagged for Reviewer Verification]", style = MaterialTheme.typography.labelSmall, color = Color(0xFF0D47A1))
                                }
                                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    OutlinedButton(onClick = {
                                        if (!voice.speak(readbackText)) {
                                            onSetVoiceFeedback("Offline Kannada TTS voice unavailable; verify the Kannada read-back text above.")
                                        }
                                    }) {
                                        Icon(Icons.AutoMirrored.Filled.VolumeUp, contentDescription = null, modifier = Modifier.size(16.dp))
                                        Spacer(Modifier.width(4.dp))
                                        Text("Read Back")
                                    }
                                    OutlinedButton(onClick = { vm.rejectProposal() }) {
                                        Text(if (vm.uiKannada) "ತಿದ್ದು" else "Correct")
                                    }
                                    Button(
                                        onClick = { vm.confirm() },
                                        modifier = Modifier.testTag("confirm_field_button"),
                                    ) {
                                        Text(if (vm.uiKannada) "ದೃಢೀಕರಿಸಿ" else "Confirm Field")
                                    }
                                }
                            }
                        }
                    }
                }
            }
        } else {
            Card(
                modifier = Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(containerColor = Color(0xFFE8F5E9)),
            ) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        if (vm.uiKannada) "ಎಲ್ಲಾ ಕ್ಷೇತ್ರಗಳು ಪೂರ್ಣಗೊಂಡಿವೆ" else "Final Application Preview",
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.Bold,
                    )
                    Text(
                        "Review all confirmed English values before queueing. Temporary speech/transcripts are discarded; only confirmed fields and review flags are saved.",
                        style = MaterialTheme.typography.bodySmall,
                    )
                    Button(
                        onClick = { showSubmitConfirm = true },
                        enabled = !vm.busy,
                        modifier = Modifier
                            .fillMaxWidth()
                            .testTag("queue_submit_button"),
                    ) {
                        Text(if (vm.uiKannada) "ದೃಢೀಕರಿಸಿ ಮತ್ತು ಸಿಂಕ್ ಕ್ಯೂಗೆ ಸೇರಿಸಿ" else "Queue Completed Form for Sync")
                    }
                }
            }
        }

        if (vm.confirmed.isNotEmpty()) {
            Text(
                if (vm.uiKannada) "ದೃಢೀಕರಿಸಿದ ಕ್ಷೇತ್ರಗಳು" else "Confirmed Fields",
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.Bold,
            )
            form.fields.filter { it.key in vm.confirmed }.forEach { field ->
                val rawVal = vm.confirmed.getValue(field.key)
                Card(border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 12.dp, vertical = 8.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(field.label, style = MaterialTheme.typography.labelMedium)
                            Text(field.display(rawVal), fontWeight = FontWeight.Medium)
                            if (field.key in vm.flags) {
                                Text("Review flagged", style = MaterialTheme.typography.labelSmall, color = Color(0xFF0D47A1))
                            }
                        }
                        IconButton(onClick = { vm.edit(field) }, modifier = Modifier.testTag("edit_${field.key}")) {
                            Icon(Icons.Default.Edit, contentDescription = "Edit ${field.label}")
                        }
                    }
                }
            }
        }
    }

    if (showSubmitConfirm) {
        AlertDialog(
            onDismissRequest = { showSubmitConfirm = false },
            title = { Text("Confirm Final Submission") },
            text = {
                Text("Queue ${form.title} (${form.fields.size} fields) into encrypted local outbox with a unique idempotency UUID?")
            },
            confirmButton = {
                Button(
                    onClick = {
                        showSubmitConfirm = false
                        vm.submit()
                    },
                    modifier = Modifier.testTag("confirm_queue_dialog_button"),
                ) {
                    Text("Confirm & Queue")
                }
            },
            dismissButton = {
                TextButton(onClick = { showSubmitConfirm = false }) { Text("Cancel") }
            },
        )
    }
}

@Composable
private fun SyncAndModelDialog(
    vm: FormsViewModel,
    onDismiss: () -> Unit,
) {
    var baseUrl by remember { mutableStateOf(vm.serverBase) }
    var username by remember { mutableStateOf("submitter@janavani.demo") }
    var password by remember { mutableStateOf("") }
    var manualToken by remember { mutableStateOf("") }
    var feedback by remember { mutableStateOf<String?>(null) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Sync Server & Offline Models") },
        text = {
            Column(
                modifier = Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                OutlinedTextField(
                    value = baseUrl,
                    onValueChange = { baseUrl = it },
                    label = { Text("API Base URL") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = username,
                    onValueChange = { username = it },
                    label = { Text("Submitter Username") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = password,
                    onValueChange = { password = it },
                    label = { Text("Password") },
                    visualTransformation = PasswordVisualTransformation(),
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Button(
                    onClick = {
                        vm.loginAndConfigure(baseUrl, username, password) { err ->
                            feedback = err ?: "Signed in and configured sync."
                        }
                    },
                    enabled = !vm.busy,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text("Sign In to Demo API")
                }
                HorizontalDivider()
                OutlinedTextField(
                    value = manualToken,
                    onValueChange = { manualToken = it },
                    label = { Text("Or Paste Bearer Token") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedButton(
                    onClick = {
                        vm.configureToken(baseUrl, manualToken) { err ->
                            feedback = err ?: "Token saved."
                        }
                    },
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text("Save Token")
                }
                HorizontalDivider()
                Text(
                    "ML Kit Kannada→English: ${if (vm.capabilities.mlKitModelDownloaded) "Downloaded (offline ready)" else "Not downloaded"}",
                    style = MaterialTheme.typography.bodySmall,
                )
                OutlinedButton(
                    onClick = {
                        vm.provisionOfflineTranslation { err ->
                            feedback = err ?: "ML Kit Kannada→English model downloaded."
                        }
                    },
                    enabled = !vm.busy && vm.isOnline,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text("Download Offline ML Kit Model")
                }
                feedback?.let {
                    Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
                }
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) { Text("Close") }
        },
    )
}
