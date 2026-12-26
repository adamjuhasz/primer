plugins {
    kotlin("jvm")
    application
}
kotlin { jvmToolchain(17) }
dependencies {
    implementation(project(":core"))
    implementation(project(":content"))
    testImplementation("junit:junit:4.13.2")
}
application { mainClass.set("primer.virtual.SessionKt") }
val root = rootProject.projectDir.parentFile
tasks.named<JavaExec>("run") {
    workingDir(root)
    systemProperty("primer.root", root.absolutePath)
}
tasks.test {
    systemProperty("primer.root", root.absolutePath)
    systemProperty("java.awt.headless", "true")
    systemProperty("primer.workerClasspath", sourceSets.main.get().runtimeClasspath.asPath)
    inputs.dir(root.resolve("contracts"))
    inputs.file(root.resolve("fixtures/packs/demo.primer"))
}
