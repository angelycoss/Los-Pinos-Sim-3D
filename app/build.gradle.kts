plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// ── VERSIÓN ── Para publicar una versión nueva solo se cambia esta línea (0.0.1 → 0.0.2 …).
// El versionCode se calcula solo (mayor*10000 + menor*100 + parche) y siempre sube.
val gameVersion = "0.0.6"
val gameVersionCode = gameVersion.split(".").let { it[0].toInt() * 10000 + it[1].toInt() * 100 + it[2].toInt() }

android {
    namespace = "com.claude.lospinossim3d"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.claude.lospinossim3d"   // NO CAMBIAR NUNCA
        minSdk = 24
        targetSdk = 34
        versionCode = gameVersionCode
        versionName = gameVersion
    }

    // Firma sencilla: clave fija incluida en el repositorio (app/debug.keystore). Todas las versiones llevan
    // la misma firma, así se instalan una encima de otra. (Decisión del usuario: proyecto personal, no se comparte.)
    signingConfigs {
        create("rel") {
            storeFile = file("debug.keystore")
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("rel")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
