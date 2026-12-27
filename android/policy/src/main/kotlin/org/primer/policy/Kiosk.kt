package org.primer.policy

import android.app.Activity
import android.app.ActivityManager
import android.app.KeyguardManager
import android.app.admin.DeviceAdminReceiver
import android.app.admin.DevicePolicyManager
import android.content.ComponentName
import android.content.Intent
import android.content.IntentFilter
import android.os.UserManager
import android.util.Log

class PrimerAdmin : DeviceAdminReceiver()

object Kiosk {
    private var homeConfigured = false
    private val restrictions = listOf(
        UserManager.DISALLOW_ADD_USER,
        UserManager.DISALLOW_CONFIG_WIFI,
        UserManager.DISALLOW_CONFIG_BLUETOOTH,
        UserManager.DISALLOW_BLUETOOTH_SHARING,
        UserManager.DISALLOW_CONFIG_TETHERING,
        UserManager.DISALLOW_INSTALL_APPS,
        UserManager.DISALLOW_UNINSTALL_APPS,
        UserManager.DISALLOW_FACTORY_RESET,
        UserManager.DISALLOW_SAFE_BOOT,
        UserManager.DISALLOW_MOUNT_PHYSICAL_MEDIA,
        UserManager.DISALLOW_USB_FILE_TRANSFER,
        UserManager.DISALLOW_CREATE_WINDOWS,
        // Prevent App info and Close app from becoming child-visible crash controls.
        // Recovery is still measured independently by the external fault harness.
        UserManager.DISALLOW_SYSTEM_ERROR_DIALOGS,
    )

    /** Hide global actions only on supervised deployments with separate adult maintenance. */
    fun enter(
        activity: Activity,
        verified: (Boolean) -> Unit = {},
        allowPowerMenu: Boolean = true,
    ): Boolean {
        val policy = activity.getSystemService(DevicePolicyManager::class.java)
        val app = activity.packageName
        if (!policy.isDeviceOwnerApp(app)) return false
        if (activity.getSystemService(KeyguardManager::class.java).isKeyguardLocked) return false

        val admin = ComponentName(activity, PrimerAdmin::class.java)
        val users = activity.getSystemService(UserManager::class.java)
        for (restriction in restrictions) {
            if (!users.hasUserRestriction(restriction)) policy.addUserRestriction(admin, restriction)
            check(users.hasUserRestriction(restriction))
        }

        val home = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME)
        // A matching default launcher alone does not establish persistent HOME.
        if (!homeConfigured || home.resolveActivity(activity.packageManager) != activity.componentName) {
            val filter = IntentFilter(Intent.ACTION_MAIN).apply {
                addCategory(Intent.CATEGORY_HOME)
                addCategory(Intent.CATEGORY_DEFAULT)
            }
            policy.addPersistentPreferredActivity(admin, filter, activity.componentName)
            check(home.resolveActivity(activity.packageManager) == activity.componentName)
            homeConfigured = true
        }
        val features = DevicePolicyManager.LOCK_TASK_FEATURE_BLOCK_ACTIVITY_START_IN_TASK or
            (if (allowPowerMenu) DevicePolicyManager.LOCK_TASK_FEATURE_GLOBAL_ACTIONS else 0)
        if (policy.getLockTaskFeatures(admin) != features) policy.setLockTaskFeatures(admin, features)
        check(policy.getLockTaskFeatures(admin) == features)
        if (!policy.getLockTaskPackages(admin).contentEquals(arrayOf(app))) {
            policy.setLockTaskPackages(admin, arrayOf(app))
        }
        check(policy.getLockTaskPackages(admin).contentEquals(arrayOf(app)))
        check(policy.isLockTaskPermitted(app))

        val manager = activity.getSystemService(ActivityManager::class.java)
        when (manager.lockTaskModeState) {
            ActivityManager.LOCK_TASK_MODE_LOCKED -> return true
            ActivityManager.LOCK_TASK_MODE_NONE -> activity.startLockTask()
            else -> error("Screen pinning is not device-owner lockdown")
        }
        // Android 13 posts the transition to a system handler. Check once after the
        // request, without polling or treating the request itself as proof.
        activity.window.decorView.postDelayed({
            if (!activity.isDestroyed) {
                val locked = runCatching {
                    manager.lockTaskModeState == ActivityManager.LOCK_TASK_MODE_LOCKED &&
                        policy.isDeviceOwnerApp(app) && policy.isLockTaskPermitted(app) &&
                        !activity.getSystemService(KeyguardManager::class.java).isKeyguardLocked
                }.getOrDefault(false)
                Log.i("Primer", "lock task verification locked=$locked")
                verified(locked)
            }
        }, 250L)
        return manager.lockTaskModeState == ActivityManager.LOCK_TASK_MODE_LOCKED
    }
}
