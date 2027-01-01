import groovy.json.JsonOutput
import groovy.json.JsonSlurper

plugins {
    id("com.android.application")
    id("com.chaquo.python")
}

val metadata = rootProject.file("../pyproject.toml").readText()
val release = requireNotNull(Regex("""(?m)^version = "(\d+)\.(\d+)\.(\d+)"\s*$""").find(metadata))
val (major, minor, patch) = release.destructured
require(minor.toInt() < 100 && patch.toInt() < 100)

android {
    namespace = "io.github.deba608.debloatkit"
    compileSdk = 37
    defaultConfig {
        applicationId = "io.github.deba608.debloatkit"
        minSdk = 30
        targetSdk = 37
        versionName = "$major.$minor.$patch"
        versionCode = major.toInt() * 10000 + minor.toInt() * 100 + patch.toInt()
        ndk { abiFilters += listOf("arm64-v8a", "armeabi-v7a") }
    }
    buildFeatures { aidl = true }
}

val catalogDirectory = layout.buildDirectory.dir("generated/catalog")
val bundleCatalog = tasks.register<Exec>("bundleCatalog") {
    workingDir(rootProject.file(".."))
    inputs.files(
        rootProject.file("../debloat/android/policy.py"),
        rootProject.file("../tools/bundle_uad.py"),
    )
    outputs.dir(catalogDirectory)
    commandLine("python", "-m", "tools.bundle_uad", catalogDirectory.get().asFile.absolutePath)
    val localList = providers.gradleProperty("uadList").orNull
    if (localList != null) {
        val input = rootProject.file(localList)
        inputs.file(input)
        args(input.absolutePath)
    } else if (gradle.startParameter.isOffline) {
        doFirst { error("Supply -PuadList=/path/to/uad_lists.json for offline builds") }
    }
}

val pythonSources = tasks.register<Sync>("syncPythonSources") {
    from(rootProject.file("../debloat")) {
        into("debloat")
        exclude("**/__pycache__/**", "**/*.pyc")
    }
    from(bundleCatalog) { into("debloat/data") }
    into(layout.buildDirectory.dir("generated/python"))
}

chaquopy {
    defaultConfig {
        version = "3.11"
        extractPackages("debloat")
    }
    // Chaquopy reads a folder path here, not a task, so the build depends on the sync below.
    sourceSets.getByName("main") { srcDir("build/generated/python") }
}

tasks.named("preBuild") { dependsOn(pythonSources) }
tasks.matching { it.name.startsWith("merge") && it.name.endsWith("PythonSources") }
    .configureEach { dependsOn(pythonSources) }

// Chaquopy writes an unordered map. Serialize the same keys and digests in
// stable order before Android packages the assets.
tasks.matching { it.name == "generateReleasePythonBuildAssets" }.configureEach {
    doLast {
        val metadata = outputs.files.asFileTree.matching { include("**/build.json") }.singleFile
        val parsed = JsonSlurper().parseText(metadata.readText()) as Map<*, *>
        val assets = parsed["assets"] as Map<*, *>
        val ordered = parsed.entries.associate { it.key.toString() to it.value }.toSortedMap()
        ordered["assets"] = assets.entries.associate { it.key.toString() to it.value }.toSortedMap()
        metadata.writeText(JsonOutput.toJson(ordered))
    }
}

dependencies {
    implementation("dev.rikka.shizuku:api:13.1.5")
    implementation("dev.rikka.shizuku:provider:13.1.5")
}
