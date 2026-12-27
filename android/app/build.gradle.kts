import java.security.MessageDigest
import java.util.HexFormat

plugins {
    id("com.android.application")
    kotlin("android")
}
android {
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
    sourceSets["lab"].java.srcDir("src/appliance/java")
    sourceSets["lab"].manifest.srcFile("src/appliance/AndroidManifest.xml")
}
kotlin { jvmToolchain(17) }
dependencies {
    implementation(project(":core"))
    implementation(project(":content"))
    add("applianceImplementation", project(":policy"))
    add("stockLabImplementation", project(":policy"))
    add("stockFaultImplementation", project(":policy"))
    add("connectedLabImplementation", project(":policy"))
    add("connectedLabImplementation", project(":illustrations"))
    add("labImplementation", project(":policy"))
    debugImplementation(project(":policy"))
    add("faultImplementation", project(":policy"))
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
tasks.matching { it.name in setOf("preLabBuild", "preStockLabBuild", "preStockFaultBuild", "preConnectedLabBuild") }
    .configureEach { dependsOn(labBook) }

// The private benchmark folder is ignored by Git. A fresh checkout still builds without art.
val flashBook by tasks.registering(Sync::class) {
    val pins = file("../../contracts/pip-flash-v2.sha256")
    val pictures = file("../../bench/results/primer-images/pictures")
    inputs.file(pins)
    val pages = pins.readLines().associate { it.substringAfter("  ") to it.substringBefore("  ") }
    from(pictures) {
        include(pages.keys)
        into("flash-v2")
    }
    doFirst {
        for ((name, expected) in pages) {
            val page = pictures.resolve(name)
            check(page.length() in 1..8388608)
            val actual = MessageDigest.getInstance("SHA-256").digest(page.readBytes())
            check(HexFormat.of().formatHex(actual) == expected) { "Changed Flash V2 image" }
        }
    }
    into(layout.buildDirectory.dir("flash-assets"))
}
android.sourceSets["connectedLab"].assets.srcDir(layout.buildDirectory.dir("flash-assets"))
tasks.matching { it.name == "preConnectedLabBuild" }.configureEach { dependsOn(flashBook) }
