package io.github.deba608.debloatkit

import android.content.Context
import android.os.Binder
import android.os.Process
import java.io.IOException
import java.util.concurrent.ExecutionException
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException
import kotlin.system.exitProcess

// Shizuku 13+ supplies the installing package's context, including its actual UID.
class ShellService(context: Context) : IShellService.Stub() {
    private val ownerUid = context.applicationInfo.uid
    private val readers = Executors.newCachedThreadPool()

    override fun exec(command: String, timeoutMs: Long): ShellResult {
        if (Process.myUid() != Process.SHELL_UID || Binder.getCallingUid() != ownerUid) {
            throw SecurityException("Shell access is restricted to Debloat Kit.")
        }
        require(timeoutMs > 0)
        // Binder carries only a few exception types back to the app; anything else would end this service.
        val process = try {
            ProcessBuilder("/system/bin/sh", "-c", command).start()
        } catch (error: IOException) {
            throw IllegalStateException("Could not start the shell: ${error.message}")
        }
        val out = readers.submit<String> { process.inputStream.bufferedReader().use { it.readText() } }
        val err = readers.submit<String> { process.errorStream.bufferedReader().use { it.readText() } }
        val deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(timeoutMs)
        try {
            process.outputStream.close()
            if (!process.waitFor(timeoutMs, TimeUnit.MILLISECONDS)) throw TimeoutException()
            return ShellResult(
                process.exitValue(),
                out.get(deadline - System.nanoTime(), TimeUnit.NANOSECONDS),
                err.get(deadline - System.nanoTime(), TimeUnit.NANOSECONDS),
            )
        } catch (_: TimeoutException) {
            throw IllegalStateException("Shell command timed out.")
        } catch (error: ExecutionException) {
            throw IllegalStateException("Could not read the shell output: ${error.cause?.message}")
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
            throw IllegalStateException("Shell command was interrupted.")
        } finally {
            if (process.isAlive) process.destroyForcibly()
            out.cancel(true)
            err.cancel(true)
        }
    }

    override fun destroy() {
        val caller = Binder.getCallingUid()
        if (caller != ownerUid && caller != Process.SHELL_UID && caller != 0) {
            throw SecurityException()
        }
        exitProcess(0)
    }
}
