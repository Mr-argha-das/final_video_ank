package com.example.videocall_app

import android.app.Activity
import android.content.ComponentName
import android.content.pm.PackageManager
import android.util.Log

object AppIconManager {
    private val iconAliases = listOf(
        "icon_music",
        "icon_calculator",
        "icon_camera",
        "icon_chat",
        "icon_maps",
        "icon_pulse",
        "icon_wave",
        "icon_royal",
        "icon_aurora",
    )

    fun setIcon(activity: Activity, iconName: String?): Boolean {
        val packageManager = activity.packageManager
        val packageName = activity.packageName
        val defaultComponent = ComponentName(packageName, "$packageName.MainActivity")

        try {
            for (alias in iconAliases) {
                val aliasComponent = ComponentName(packageName, "$packageName.$alias")
                val shouldEnable = alias == iconName
                packageManager.setComponentEnabledSetting(
                    aliasComponent,
                    if (shouldEnable) PackageManager.COMPONENT_ENABLED_STATE_ENABLED else PackageManager.COMPONENT_ENABLED_STATE_DISABLED,
                    PackageManager.DONT_KILL_APP,
                )
            }

            packageManager.setComponentEnabledSetting(
                defaultComponent,
                PackageManager.COMPONENT_ENABLED_STATE_ENABLED,
                PackageManager.DONT_KILL_APP,
            )

            return true
        } catch (e: Exception) {
            Log.e("AppIconManager", "Failed to change launcher icon", e)
            return false
        }
    }

    fun restoreDefaultIfNeeded(activity: Activity): Boolean {
        val prefs = activity.getSharedPreferences("FlutterSharedPreferences", Activity.MODE_PRIVATE)
        val saved = prefs.getString("selected_app_icon", "default") ?: "default"
        return if (saved == "default") {
            setIcon(activity, null)
        } else {
            setIcon(activity, saved)
        }
    }
}
