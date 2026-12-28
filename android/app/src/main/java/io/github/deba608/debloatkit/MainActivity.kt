package io.github.deba608.debloatkit

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import rikka.shizuku.Shizuku
import java.io.ByteArrayInputStream
import kotlin.concurrent.thread

/** The existing Debloat Kit page, served by the bundled Python engine on 127.0.0.1. */
class MainActivity : Activity() {
    private lateinit var web: WebView
    @Volatile private var origin = ""

    private val binderDead = Shizuku.OnBinderDeadListener { runOnUiThread { backToSetup() } }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ShizukuBridge.init(this)
        web = WebView(this)
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            setSupportMultipleWindows(false)
        }
        web.webViewClient = LocalOnly()
        setContentView(web)
        Shizuku.addBinderDeadListener(binderDead)
        if (!Python.isStarted()) Python.start(AndroidPlatform(this))
        val home = filesDir.absolutePath
        thread(name = "debloat-start") {
            // One server per process. Each attach gets a fresh single-use login.
            val url = Python.getInstance().getModule("debloat.phone")
                .callAttr("start", ShizukuBridge, home).toString()
            val address = Uri.parse(url)
            origin = "${address.scheme}://${address.authority}"
            runOnUiThread { if (!isDestroyed) web.loadUrl(url) }
        }
    }

    override fun onResume() {
        super.onResume()
        if (!ShizukuBridge.ready()) backToSetup()
    }

    override fun onDestroy() {
        Shizuku.removeBinderDeadListener(binderDead)
        web.destroy()
        super.onDestroy()
    }

    private fun backToSetup() {
        if (isFinishing) return
        startActivity(Intent(this, SetupActivity::class.java))
        finish()
    }

    private fun local(uri: Uri) = origin.isNotEmpty() && "${uri.scheme}://${uri.authority}" == origin

    private inner class LocalOnly : WebViewClient() {
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            val uri = request.url
            if (local(uri)) return false
            // Only a link the person tapped leaves the app, and only to the phone's browser.
            if (uri.scheme == "https" && request.hasGesture()) {
                startActivity(Intent(Intent.ACTION_VIEW, uri))
            }
            return true
        }

        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
            if (local(request.url)) return null
            return WebResourceResponse("text/plain", "utf-8", 403, "Blocked", emptyMap(), ByteArrayInputStream(ByteArray(0)))
        }
    }
}
