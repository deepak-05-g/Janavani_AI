package org.janavani

import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import com.google.mlkit.common.model.DownloadConditions
import com.google.mlkit.common.model.RemoteModelManager
import com.google.mlkit.nl.translate.TranslateLanguage
import com.google.mlkit.nl.translate.TranslateRemoteModel
import com.google.mlkit.nl.translate.Translation
import com.google.mlkit.nl.translate.TranslatorOptions
import kotlinx.coroutines.tasks.await
import java.util.Locale

data class VoiceCapabilities(
    val onDeviceSttAvailable: Boolean = false,
    val offlineKannadaTtsAvailable: Boolean = false,
    val icuTransliterationAvailable: Boolean = Build.VERSION.SDK_INT >= 29,
    val mlKitModelDownloaded: Boolean = false,
)

class KannadaVoice(
    private val context: Context,
    private val onReadyChanged: (Boolean) -> Unit = {},
) {
    private var recognizer: SpeechRecognizer? = null
    private var ready = false
    private var tts: TextToSpeech? = null

    init {
        tts = TextToSpeech(context) { status ->
            ready = status == TextToSpeech.SUCCESS
            onReadyChanged(hasOfflineKannadaVoice())
        }
    }

    fun isOnDeviceSttAvailable(): Boolean =
        Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(context)

    fun hasOfflineKannadaVoice(): Boolean {
        val engine = tts ?: return false
        if (!ready) return false
        return runCatching {
            engine.voices?.any {
                it.locale.language == "kn" &&
                    !it.isNetworkConnectionRequired &&
                    "notInstalled" !in it.features.orEmpty()
            } == true
        }.getOrDefault(false)
    }

    fun speak(text: String): Boolean {
        val engine = tts ?: return false
        if (!ready) return false
        val local = runCatching {
            engine.voices?.firstOrNull {
                it.locale.language == "kn" &&
                    !it.isNetworkConnectionRequired &&
                    "notInstalled" !in it.features.orEmpty()
            }
        }.getOrNull() ?: return false
        if (engine.setVoice(local) != TextToSpeech.SUCCESS) return false
        return engine.speak(text, TextToSpeech.QUEUE_FLUSH, null, "janavani_prompt") == TextToSpeech.SUCCESS
    }

    fun listen(answer: (String?) -> Unit) {
        if (!isOnDeviceSttAvailable()) {
            answer(null)
            return
        }
        tts?.stop()
        try {
            recognizer?.destroy()
            val mic = SpeechRecognizer.createOnDeviceSpeechRecognizer(context)
            recognizer = mic
            mic.setRecognitionListener(object : RecognitionListener {
                override fun onResults(results: Bundle?) {
                    val confidence = results?.getFloatArray(SpeechRecognizer.CONFIDENCE_SCORES)?.firstOrNull()
                    val text = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                    if (recognizer == mic) {
                        answer(
                            text?.takeIf {
                                it.isNotBlank() && (confidence == null || confidence < 0f || confidence >= 0.65f)
                            }
                        )
                    }
                }

                override fun onError(error: Int) {
                    if (recognizer == mic) answer(null)
                }

                override fun onReadyForSpeech(params: Bundle?) {}
                override fun onBeginningOfSpeech() {}
                override fun onRmsChanged(rmsdB: Float) {}
                override fun onBufferReceived(buffer: ByteArray?) {}
                override fun onEndOfSpeech() {}
                override fun onPartialResults(partialResults: Bundle?) {}
                override fun onEvent(eventType: Int, params: Bundle?) {}
            })
            mic.startListening(
                Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                    putExtra(RecognizerIntent.EXTRA_LANGUAGE, "kn-IN")
                    putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                    putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
                    putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false)
                }
            )
        } catch (_: RuntimeException) {
            answer(null)
        }
    }

    fun cancel() {
        val mic = recognizer
        recognizer = null
        mic?.destroy()
        tts?.stop()
    }

    fun close() {
        cancel()
        tts?.shutdown()
        tts = null
    }
}

object KannadaEnglish {
    private val model by lazy { TranslateRemoteModel.Builder(TranslateLanguage.KANNADA).build() }
    private val manager get() = RemoteModelManager.getInstance()

    suspend fun isModelDownloaded(): Boolean =
        runCatching { manager.isModelDownloaded(model).await() }.getOrDefault(false)

    suspend fun provision() {
        manager.download(model, DownloadConditions.Builder().build()).await()
    }

    internal fun transliterateKannada(s: String): String {
        if (Build.VERSION.SDK_INT >= 29 && s.any { it in 'ಀ'..'೿' }) {
            return android.icu.text.Transliterator
                .getInstance("Kannada-Latin; Latin-ASCII")
                .transliterate(s)
                .split(Regex("\\s+"))
                .filter { it.isNotBlank() }
                .joinToString(" ") { word ->
                    word.replaceFirstChar { ch -> ch.titlecase(Locale.ROOT) }
                }
        }
        return s
    }

    suspend fun normalize(
        field: Field,
        input: String,
        unitAliases: Map<String, List<String>> = emptyMap(),
    ): Triple<String, Boolean, String?> {
        val prepared = field.prepareWithHint(input, unitAliases, ::transliterateKannada)
        val value = prepared.value
        if (field.kind != "text" || value.none { it in 'ಀ'..'೿' }) {
            return Triple(value, false, prepared.unitHint)
        }
        check(manager.isModelDownloaded(model).await()) {
            "Offline Kannada-English translation model not downloaded."
        }
        val translator = Translation.getClient(
            TranslatorOptions.Builder()
                .setSourceLanguage(TranslateLanguage.KANNADA)
                .setTargetLanguage(TranslateLanguage.ENGLISH)
                .build()
        )
        return try {
            val translated = translator.translate(value).await().trim()
            val formatted = if (translated.isNotEmpty()) {
                translated.replaceFirstChar { it.uppercaseChar() }
            } else {
                translated
            }
            Triple(formatted, true, prepared.unitHint)
        } finally {
            translator.close()
        }
    }
}
