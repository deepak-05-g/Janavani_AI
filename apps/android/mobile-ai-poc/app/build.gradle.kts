plugins {
    id("com.android.application")
}

val modelAssetDirectory = providers.environmentVariable("JANAVANI_MOBILE_TTS_ASSETS")

android {
    namespace = "org.janavaniai.mobilepoc"
    compileSdk = 35

    defaultConfig {
        applicationId = "org.janavaniai.mobilepoc"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "0.1"
        ndk {
            abiFilters += "arm64-v8a"
        }
    }

    if (modelAssetDirectory.isPresent) {
        sourceSets.getByName("main").assets.srcDir(modelAssetDirectory.get())
    }
}

dependencies {
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.22.0")
}
