import java.security.MessageDigest

plugins {
    id("com.android.application")
    kotlin("android")
}
// Share the unscaled source artwork with the firmware.
val iconRes = layout.buildDirectory.dir("generated/primerIcon/res")
val primerIcon = tasks.register<Sync>("preparePrimerIcon") {
    into(iconRes)
    into("drawable-nodpi") {
        from(rootProject.file("../Primer-Icon.png"))
        from(rootProject.file("../Primer-Boot.png"))
        rename("Primer-Icon.png", "primer_icon.png")
        rename("Primer-Boot.png", "primer_cover.png")
    }
}

android {
    sourceSets["main"].res.srcDir(iconRes)
    namespace = "org.primer.book"
    compileSdk = 36
    defaultConfig {
        applicationId = "org.primer.book"
        minSdk = 30
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0-dev"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildTypes {
        create("fault") {
            initWith(getByName("debug"))
            matchingFallbacks += "debug"
            versionNameSuffix = "-fault"
        }
        release {
            isMinifyEnabled = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
        }
        create("appliance") {
            initWith(getByName("release"))
            matchingFallbacks += "release"
            versionNameSuffix = "-appliance"
            manifestPlaceholders["labOnly"] = "false"
        }
        create("stockLab") {
            initWith(getByName("appliance"))
            matchingFallbacks += "release"
            signingConfig = signingConfigs.getByName("debug")
            versionNameSuffix = "-stock-lab"
            manifestPlaceholders["stockApplication"] = ".StockApplication"
        }
        create("stockFault") {
            initWith(getByName("stockLab"))
            versionNameSuffix = "-stock-fault"
            manifestPlaceholders["stockApplication"] = ".StockFaultApplication"
        }
        create("connectedLab") {
            initWith(getByName("stockLab"))
            versionNameSuffix = "-connected-lab"
            manifestPlaceholders["stockApplication"] = ".ConnectedApplication"
        }
        create("voiceLab") {
            initWith(getByName("connectedLab"))
            versionNameSuffix = "-voice-lab"
            manifestPlaceholders["stockApplication"] = ".VoiceApplication"
            ndk.abiFilters.add("arm64-v8a")
        }
        // Unsigned engineering input for Haretic. Sign locally before preprocessed import.
        create("connectedOs") {
            initWith(getByName("appliance"))
            matchingFallbacks += "release"
            versionNameSuffix = "-connected-os"
        }
        create("lab") {
            initWith(getByName("appliance"))
            matchingFallbacks += "release"
            signingConfig = signingConfigs.getByName("debug")
            versionNameSuffix = "-lab"
            manifestPlaceholders["labOnly"] = "true"
        }
    }
    sourceSets["stockLab"].java.srcDir("src/lab/java")
    sourceSets["stockFault"].java.srcDirs("src/stockLab/java", "src/lab/java")
    sourceSets["stockFault"].manifest.srcFile("src/stockLab/AndroidManifest.xml")
    sourceSets["connectedLab"].java.srcDirs("src/stockLab/java", "src/lab/java")
    sourceSets["connectedLab"].manifest.srcFile("src/stockLab/AndroidManifest.xml")
    sourceSets["voiceLab"].java.srcDirs("src/stockLab/java", "src/lab/java", "src/connectedLab/java")
    sourceSets["voiceLab"].res.srcDir("src/connectedLab/res")
    sourceSets["voiceLab"].manifest.srcFile("src/stockLab/AndroidManifest.xml")
    sourceSets["connectedOs"].java.srcDir("src/connectedLab/java")
    sourceSets["connectedOs"].res.srcDir("src/connectedLab/res")
    sourceSets["lab"].java.srcDir("src/appliance/java")
    sourceSets["lab"].manifest.srcFile("src/appliance/AndroidManifest.xml")
}
tasks.named("preBuild") { dependsOn(primerIcon) }
kotlin { jvmToolchain(17) }
dependencies {
    implementation(project(":core"))
    implementation(project(":content"))
    add("applianceImplementation", project(":policy"))
    add("stockLabImplementation", project(":policy"))
    add("stockFaultImplementation", project(":policy"))
    add("connectedLabImplementation", project(":policy"))
    add("connectedLabImplementation", project(":illustrations"))
    add("voiceLabImplementation", project(":policy"))
    add("voiceLabImplementation", project(":illustrations"))
    add("voiceLabImplementation", project(":speech"))
    add("connectedOsImplementation", project(":policy"))
    add("connectedOsImplementation", project(":illustrations"))
    add("labImplementation", project(":policy"))
    debugImplementation(project(":policy"))
    add("faultImplementation", project(":policy"))
    testImplementation("junit:junit:4.13.2")
    androidTestImplementation("androidx.test:runner:1.6.2")
    androidTestImplementation("androidx.test:core:1.6.1")
    androidTestImplementation("androidx.test.uiautomator:uiautomator:2.3.0")
}
val testKey by tasks.registering(Copy::class) {
    from("../../contracts/TEST.der")
    into(layout.buildDirectory.dir("test-key"))
}
android.sourceSets["debug"].assets.srcDir(layout.buildDirectory.dir("test-key"))
android.sourceSets["fault"].java.srcDir("src/debug/java")
android.sourceSets["fault"].assets.srcDir(layout.buildDirectory.dir("test-key"))
tasks.matching { it.name == "preDebugBuild" || it.name == "preFaultBuild" }.configureEach { dependsOn(testKey) }
android.sourceSets["androidTest"].assets.srcDirs("../../contracts/vectors", "../../fixtures/packs")

val labBook by tasks.registering(Sync::class) {
    from("../../contracts/TEST.der", "../../fixtures/packs/demo.primer")
    into(layout.buildDirectory.dir("lab-assets"))
}
android.sourceSets["lab"].assets.srcDir(layout.buildDirectory.dir("lab-assets"))
android.sourceSets["stockLab"].assets.srcDir(layout.buildDirectory.dir("lab-assets"))
android.sourceSets["stockFault"].assets.srcDir(layout.buildDirectory.dir("lab-assets"))
android.sourceSets["connectedLab"].assets.srcDir(layout.buildDirectory.dir("lab-assets"))
android.sourceSets["voiceLab"].assets.srcDir(layout.buildDirectory.dir("lab-assets"))
tasks.matching { it.name in setOf("preLabBuild", "preStockLabBuild", "preStockFaultBuild", "preConnectedLabBuild", "preVoiceLabBuild") }
    .configureEach { dependsOn(labBook) }

val speechModel = tasks.register<Sync>("prepareSpeechModel") {
    val archive = rootProject.file("../.local/speech/vosk-model-small-en-us-0.15.zip")
    inputs.file(archive)
    from(archive)
    into(layout.buildDirectory.dir("speech-model"))
    doFirst {
        val digest = MessageDigest.getInstance("SHA-256")
        archive.inputStream().use { input ->
            val buffer = ByteArray(65536)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                digest.update(buffer, 0, count)
            }
        }
        check(digest.digest().joinToString("") { "%02x".format(it) } ==
            "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498") {
            "Unexpected speech model. Run bash tooling/speech-model.sh from the repository."
        }
    }
}
android.sourceSets["voiceLab"].assets.srcDir(layout.buildDirectory.dir("speech-model"))
tasks.matching { it.name == "preVoiceLabBuild" }.configureEach { dependsOn(speechModel) }
