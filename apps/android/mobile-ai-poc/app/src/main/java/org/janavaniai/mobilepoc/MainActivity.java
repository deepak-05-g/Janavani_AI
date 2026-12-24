package org.janavaniai.mobilepoc;

import android.app.Activity;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioTrack;
import android.os.Bundle;
import android.os.SystemClock;
import android.util.Log;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import ai.onnxruntime.OnnxTensor;
import ai.onnxruntime.OrtEnvironment;
import ai.onnxruntime.OrtSession;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.LongBuffer;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Iterator;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity {
    private static final String SAMPLE_TEXT = "ನಿಮ್ಮ ಜಮೀನು ಎರಡೂವರೆ ಎಕರೆ ಇದು ಸರಿಯೇ";
    private static final int SAMPLE_RATE = 16000;

    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private OrtSession session;
    private OrtEnvironment environment;
    private Map<String, Integer> vocabulary;
    private TextView status;
    private Button synthesizeButton;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        environment = OrtEnvironment.getEnvironment();
        status = new TextView(this);
        status.setText("Uses local app assets. No network is used.");
        status.setPadding(24, 24, 24, 24);
        synthesizeButton = new Button(this);
        synthesizeButton.setText("Synthesize Kannada sample");
        synthesizeButton.setOnClickListener(view -> startSynthesis());

        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.addView(status, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        layout.addView(synthesizeButton, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        setContentView(layout);
    }

    private void startSynthesis() {
        synthesizeButton.setEnabled(false);
        status.setText("Loading the local ONNX model and synthesizing...");
        worker.execute(() -> {
            try {
                long loadMs = loadSessionIfNeeded();
                long[] ids = tokenize(SAMPLE_TEXT);
                long[] mask = new long[ids.length];
                Arrays.fill(mask, 1L);
                long inferenceStart = SystemClock.elapsedRealtimeNanos();
                float[] waveform = infer(ids, mask);
                long inferenceMs = (SystemClock.elapsedRealtimeNanos() - inferenceStart) / 1_000_000;
                play(waveform);
                runOnUiThread(() -> status.setText(
                        "ONNX inference: " + inferenceMs + " ms; model load: " + loadMs
                                + " ms; samples: " + waveform.length));
            } catch (Exception error) {
                runOnUiThread(() -> status.setText(
                        "POC unavailable: " + error.getClass().getSimpleName() + ": "
                                + String.valueOf(error.getMessage())));
            } finally {
                runOnUiThread(() -> synthesizeButton.setEnabled(true));
            }
        });
    }

    private long loadSessionIfNeeded() throws Exception {
        if (session != null) {
            return 0;
        }
        long start = SystemClock.elapsedRealtimeNanos();
        File modelFile = copyAssetIfMissing("mms-vits.onnx");
        File vocabFile = copyAssetIfMissing("vocab.json");
        vocabulary = readVocabulary(vocabFile);
        try (OrtSession.SessionOptions options = new OrtSession.SessionOptions()) {
            options.setIntraOpNumThreads(2);
            session = environment.createSession(modelFile.getAbsolutePath(), options);
        }
        return (SystemClock.elapsedRealtimeNanos() - start) / 1_000_000;
    }

    private File copyAssetIfMissing(String name) throws Exception {
        File target = new File(getFilesDir(), name);
        if (target.isFile()) {
            return target;
        }
        File temporary = new File(getFilesDir(), name + ".tmp");
        try {
            try (InputStream input = getAssets().open(name);
                 FileOutputStream output = new FileOutputStream(temporary)) {
                byte[] buffer = new byte[8192];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    output.write(buffer, 0, count);
                }
                output.getFD().sync();
            }
            if (!temporary.renameTo(target)) {
                throw new java.io.IOException("Could not move the complete asset into app storage: " + name);
            }
        } catch (Exception error) {
            if (temporary.exists() && !temporary.delete()) {
                error.addSuppressed(new java.io.IOException("Could not remove incomplete asset: " + name));
            }
            throw error;
        }
        return target;
    }

    private Map<String, Integer> readVocabulary(File file) throws Exception {
        byte[] content = new byte[(int) file.length()];
        try (InputStream input = new java.io.FileInputStream(file)) {
            int offset = 0;
            while (offset < content.length) {
                int count = input.read(content, offset, content.length - offset);
                if (count < 0) {
                    throw new java.io.IOException("Unexpected end of vocabulary file.");
                }
                offset += count;
            }
        }
        JSONObject json = new JSONObject(new String(content, java.nio.charset.StandardCharsets.UTF_8));
        Map<String, Integer> result = new HashMap<>();
        Iterator<String> keys = json.keys();
        while (keys.hasNext()) {
            String token = keys.next();
            result.put(token, json.getInt(token));
        }
        return result;
    }

    private long[] tokenize(String text) throws Exception {
        Integer pad = vocabulary.get("'");
        if (pad == null || pad != 0) {
            throw new IllegalStateException("Pinned VITS vocabulary must use pad token ID 0.");
        }
        long[] scratch = new long[text.codePointCount(0, text.length()) * 2 + 1];
        int size = 0;
        scratch[size++] = pad;
        for (int offset = 0; offset < text.length();) {
            int codePoint = text.codePointAt(offset);
            offset += Character.charCount(codePoint);
            String token = new String(Character.toChars(codePoint));
            Integer tokenId = vocabulary.get(token);
            if (tokenId == null) {
                throw new IllegalArgumentException(
                        "Character is not present in the pinned Kannada vocabulary: " + token);
            }
            scratch[size++] = tokenId;
            scratch[size++] = pad;
        }
        if (size <= 1) {
            throw new IllegalArgumentException("Text contains no characters supported by the Kannada vocabulary.");
        }
        return Arrays.copyOf(scratch, size);
    }

    private float[] infer(long[] ids, long[] mask) throws Exception {
        OnnxTensor tokenTensor = OnnxTensor.createTensor(
                environment, LongBuffer.wrap(ids), new long[]{1, ids.length});
        OnnxTensor maskTensor = OnnxTensor.createTensor(
                environment, LongBuffer.wrap(mask), new long[]{1, mask.length});
        Map<String, OnnxTensor> inputs = new HashMap<>();
        inputs.put("input_ids", tokenTensor);
        inputs.put("attention_mask", maskTensor);
        try (OrtSession.Result outputs = session.run(inputs)) {
            float[][] batch = (float[][]) outputs.get(0).getValue();
            if (batch.length != 1 || batch[0].length == 0) {
                throw new IllegalStateException("ONNX model returned an empty waveform.");
            }
            return batch[0];
        } finally {
            tokenTensor.close();
            maskTensor.close();
        }
    }

    private void play(float[] waveform) throws Exception {
        short[] pcm = new short[waveform.length];
        for (int i = 0; i < waveform.length; i++) {
            float sample = Math.max(-1.0f, Math.min(1.0f, waveform[i]));
            pcm[i] = (short) (sample * Short.MAX_VALUE);
        }
        AudioFormat format = new AudioFormat.Builder()
                .setSampleRate(SAMPLE_RATE)
                .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .build();
        AudioAttributes attributes = new AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                .build();
        int minBuffer = AudioTrack.getMinBufferSize(
                SAMPLE_RATE, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT);
        AudioTrack track = new AudioTrack.Builder()
                .setAudioAttributes(attributes)
                .setAudioFormat(format)
                .setBufferSizeInBytes(Math.max(minBuffer, pcm.length * Short.BYTES))
                .setTransferMode(AudioTrack.MODE_STATIC)
                .build();
        try {
            if (track.getState() != AudioTrack.STATE_INITIALIZED) {
                throw new IllegalStateException("AudioTrack failed to initialize.");
            }
            int written = track.write(pcm, 0, pcm.length);
            if (written != pcm.length) {
                throw new IllegalStateException("AudioTrack accepted only " + written + " samples.");
            }
            track.play();
            long deadline = SystemClock.elapsedRealtime()
                    + Math.max(3000, pcm.length * 1000L / SAMPLE_RATE + 2000);
            while (track.getPlaybackHeadPosition() < pcm.length) {
                if (SystemClock.elapsedRealtime() > deadline) {
                    throw new IllegalStateException("Audio playback timed out.");
                }
                Thread.sleep(20);
            }
        } finally {
            track.release();
        }
    }

    @Override
    protected void onDestroy() {
        worker.execute(this::closeSession);
        worker.shutdown();
        super.onDestroy();
    }

    private void closeSession() {
        if (session != null) {
            try {
                session.close();
            } catch (ai.onnxruntime.OrtException error) {
                Log.e("JanavaniTtsPoc", "Failed to close the ONNX session.", error);
            }
        }
    }
}
