plugins {
    kotlin("jvm")
}

kotlin {
    jvmToolchain(17)
}

dependencies {
    testImplementation("junit:junit:4.13.2")
}

tasks.test {
    systemProperty("primer.root", rootProject.projectDir.parentFile.absolutePath)
    inputs.dir(rootProject.file("../contracts"))
    inputs.dir(rootProject.file("../fixtures/packs"))
}
