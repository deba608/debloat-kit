package io.github.deba608.debloatkit

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.util.TypedValue
import android.view.Gravity
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import rikka.shizuku.Shizuku

/** Shown until Shizuku runs and lets Debloat Kit use it. Nothing on the phone changes here. */
class SetupActivity : Activity() {
    private lateinit var title: TextView
    private lateinit var body: TextView
    private lateinit var buttons: LinearLayout

    private val recheck = { runOnUiThread { refresh() } }
    private val binderReceived = Shizuku.OnBinderReceivedListener { recheck() }
    private val binderDead = Shizuku.OnBinderDeadListener { recheck() }
    private val permissionResult = Shizuku.OnRequestPermissionResultListener { _, _ -> recheck() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ShizukuBridge.init(this)
        val pad = dp(24)
        title = TextView(this).apply { setTextSize(TypedValue.COMPLEX_UNIT_SP, 24f) }
        body = TextView(this).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            setPadding(0, dp(12), 0, dp(20))
        }
        buttons = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(pad, pad * 2, pad, pad)
            addView(title)
            addView(body)
            addView(buttons)
        }
        setContentView(ScrollView(this).apply { addView(column) })
        Shizuku.addBinderReceivedListenerSticky(binderReceived)
        Shizuku.addBinderDeadListener(binderDead)
        Shizuku.addRequestPermissionResultListener(permissionResult)
    }

    override fun onResume() {
        super.onResume()
        refresh()
    }

    override fun onDestroy() {
        Shizuku.removeBinderReceivedListener(binderReceived)
        Shizuku.removeBinderDeadListener(binderDead)
        Shizuku.removeRequestPermissionResultListener(permissionResult)
        super.onDestroy()
    }

    private fun refresh() {
        buttons.removeAllViews()
        when {
            !ShizukuBridge.installed(this) -> show(
                "Install Shizuku first",
                "Debloat Kit removes apps with the same rights a computer gets over USB debugging. " +
                    "Shizuku gives it those rights on the phone itself, without a computer or root. " +
                    "Install Shizuku, then come back here.",
                "Get Shizuku on Google Play" to { open("https://play.google.com/store/apps/details?id=${ShizukuBridge.SHIZUKU_PACKAGE}") },
                "Get Shizuku from GitHub" to { open("https://github.com/RikkaApps/Shizuku/releases") },
            )
            !ShizukuBridge.running() -> show(
                "Start Shizuku",
                "1. Connect to Wi-Fi and turn on Developer options and Wireless debugging.\n" +
                    "2. Open Shizuku and tap Pair, then Start under \"Start via Wireless debugging\".\n" +
                    "3. Come back here.\n\n" +
                    "Shizuku stops when the phone restarts. Start it again each time.",
                "Open Shizuku" to { openShizuku() },
                "Check again" to { refresh() },
            )
            !ShizukuBridge.permitted() -> show(
                "Allow Debloat Kit",
                "Shizuku asks whether Debloat Kit may use it. Nothing on the phone changes until you " +
                    "review and confirm each change.",
                "Allow" to { Shizuku.requestPermission(PERMISSION_REQUEST) },
            )
            !ShizukuBridge.shellMode() -> show(
                "Start Shizuku without root",
                "Shizuku is running with root. Debloat Kit uses only the rights a computer gets over " +
                    "USB debugging, so it needs Shizuku started that way.\n\n" +
                    "Open Shizuku, stop it, and start it again with \"Start via Wireless debugging\".",
                "Open Shizuku" to { openShizuku() },
                "Check again" to { refresh() },
            )
            else -> {
                startActivity(Intent(this, MainActivity::class.java))
                finish()
            }
        }
    }

    private fun show(heading: String, text: String, vararg actions: Pair<String, () -> Unit>) {
        title.text = heading
        body.text = text
        for ((label, action) in actions) {
            buttons.addView(Button(this).apply {
                this.text = label
                setOnClickListener { action() }
            })
        }
    }

    private fun open(url: String) {
        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
    }

    private fun openShizuku() {
        packageManager.getLaunchIntentForPackage(ShizukuBridge.SHIZUKU_PACKAGE)?.let { startActivity(it) }
    }

    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()

    companion object {
        private const val PERMISSION_REQUEST = 1
    }
}
