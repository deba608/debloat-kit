package io.github.deba608.debloatkit

import android.content.ComponentName
import android.content.Context
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.os.IBinder
import rikka.shizuku.Shizuku

/**
 * What the Python engine calls to run a shell command (see debloat/android/local.py).
 * Commands run in a Shizuku user service as the shell user, the same rights as `adb shell`.
 */
object ShizukuBridge {
    const val SHIZUKU_PACKAGE = "moe.shizuku.privileged.api"
    private const val CONNECT_TIMEOUT_MS = 10_000L
    private const val SERVICE_VERSION = 1

    private val lock = Object()
    private var service: IShellService? = null
    private var binding = false  // a bind is pending; lock.wait releases the lock, so other threads must not bind again
    private var args: Shizuku.UserServiceArgs? = null

    private val connection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName, binder: IBinder?) {
            synchronized(lock) {
                service = if (binder != null && binder.pingBinder()) IShellService.Stub.asInterface(binder) else null
                binding = false
                lock.notifyAll()
            }
        }

        override fun onServiceDisconnected(name: ComponentName) {
            synchronized(lock) {
                service = null
                binding = false
            }
        }
    }

    fun init(context: Context) {
        synchronized(lock) {
            if (args == null) {
                args = Shizuku.UserServiceArgs(ComponentName(context.packageName, ShellService::class.java.name))
                    .daemon(false)
                    .processNameSuffix("shell")
                    .version(SERVICE_VERSION)
            }
        }
    }

    fun installed(context: Context): Boolean = try {
        context.packageManager.getPackageInfo(SHIZUKU_PACKAGE, 0)
        true
    } catch (_: PackageManager.NameNotFoundException) {
        false
    }

    fun running(): Boolean = try {
        Shizuku.pingBinder() && !Shizuku.isPreV11()
    } catch (_: Throwable) {
        false
    }

    fun permitted(): Boolean = try {
        running() && Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED
    } catch (_: Throwable) {
        false
    }

    /** The service runs as the shell user only when Shizuku was started with Wireless debugging or ADB, not root. */
    fun shellMode(): Boolean = try {
        Shizuku.getUid() == android.os.Process.SHELL_UID
    } catch (_: Throwable) {
        false
    }

    @JvmStatic
    fun ready(): Boolean = permitted() && shellMode()

    @JvmStatic
    fun exec(command: String, timeoutMs: Long): ShellResult = connect().exec(command, timeoutMs)

    private fun connect(): IShellService {
        synchronized(lock) {
            service?.let { if (it.asBinder().pingBinder()) return it }
            service = null
            check(permitted()) { "Shizuku is not running or Debloat Kit is not allowed to use it." }
            if (!binding) {
                binding = true
                try {
                    Shizuku.bindUserService(checkNotNull(args) { "ShizukuBridge.init was not called." }, connection)
                } catch (error: Throwable) {
                    binding = false
                    throw error
                }
            }
            val deadline = System.currentTimeMillis() + CONNECT_TIMEOUT_MS
            while (service == null) {
                val left = deadline - System.currentTimeMillis()
                if (left <= 0) {
                    binding = false
                    error("Shizuku did not start the shell service.")
                }
                lock.wait(left)
            }
            return service!!
        }
    }
}
