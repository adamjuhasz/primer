plugins {
    id("com.android.application") version "8.13.2"
    kotlin("android") version "2.2.21"
}

val incremental = providers.gradleProperty("lightlabIncremental").orElse("").get()
val halDigest = providers.gradleProperty("lightlabHalSha256").orElse("").get()
val burst = providers.gradleProperty("lightlabBurst").orElse("false").get().toBooleanStrict()
require(incremental.matches(Regex("[A-Za-z0-9._+-]{0,128}")))
require(halDigest.isEmpty() || halDigest.matches(Regex("[0-9a-f]{64}")))
require(incremental.isEmpty() == halDigest.isEmpty())

android {
    namespace = "org.primer.lightlab"
    compileSdk = 36
    buildFeatures { buildConfig = true }
    defaultConfig {
        applicationId = "org.primer.lightlab"
        minSdk = 30
        targetSdk = 36
        buildConfigField("String", "INCREMENTAL", "\"$incremental\"")
        buildConfigField("String", "HAL_DIGEST", "\"$halDigest\"")
        buildConfigField("boolean", "BURST", burst.toString())
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

androidComponents { beforeVariants(selector().withBuildType("release")) { it.enable = false } }
kotlin { jvmToolchain(17) }
dependencies { testImplementation("junit:junit:4.13.2") }
