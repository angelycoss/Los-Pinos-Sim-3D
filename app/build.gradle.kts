plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// ── VERSIÓN ── Para publicar una versión nueva solo se cambia esta línea (0.0.1 → 0.0.2 …).
// El versionCode se calcula solo (mayor*10000 + menor*100 + parche) y siempre sube.
val gameVersion = "0.0.1"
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

    // La clave de firma NO está en el repositorio: la prepara el workflow (ver AGENTS.md).
    signingConfigs {
        create("rel") {
            val f = project.findProperty("ksFile") as String?
            if (f != null) {
                storeFile = file(f)
                storePassword = project.findProperty("ksPass") as String?
                keyAlias = "lps3d"
                keyPassword = project.findProperty("ksPass") as String?
            }
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            if (project.hasProperty("ksFile")) signingConfig = signingConfigs.getByName("rel")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
