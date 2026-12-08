package com.example.videocall_app

import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private val appIconChannel = "app_icon_manager"

    override fun onCreate(savedInstanceState: android.os.Bundle?) {
        super.onCreate(savedInstanceState)
        AppIconManager.restoreDefaultIfNeeded(this)
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, appIconChannel)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "setAppIcon" -> {
                        val iconName = call.argument<String>("icon")
                        val success = AppIconManager.setIcon(this, iconName)
                        if (success) {
                            result.success(true)
                        } else {
                            result.error("ICON_CHANGE_FAILED", "Unable to change app icon.", null)
                        }
                    }
                    else -> result.notImplemented()
                }
            }
    }
}
