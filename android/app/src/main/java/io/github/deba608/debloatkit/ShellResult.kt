package io.github.deba608.debloatkit

import android.os.Parcel
import android.os.Parcelable
import android.os.SharedMemory
import android.system.OsConstants

// Large dumpsys replies exceed Binder's transaction limit. Send their bytes by FD.
class ShellResult(
    @JvmField val exitCode: Int,
    @JvmField val stdout: String,
    @JvmField val stderr: String,
) : Parcelable {
    override fun describeContents() = Parcelable.CONTENTS_FILE_DESCRIPTOR

    override fun writeToParcel(parcel: Parcel, flags: Int) {
        val out = stdout.toByteArray()
        val err = stderr.toByteArray()
        parcel.writeInt(exitCode)
        parcel.writeInt(out.size)
        parcel.writeInt(err.size)
        if (out.isEmpty() && err.isEmpty()) return
        SharedMemory.create("shell-output", out.size + err.size).use { memory ->
            val buffer = memory.mapReadWrite()
            try {
                buffer.put(out).put(err)
            } finally {
                SharedMemory.unmap(buffer)
            }
            check(memory.setProtect(OsConstants.PROT_READ))
            memory.writeToParcel(parcel, 0)
        }
    }

    companion object {
        @JvmField val CREATOR = object : Parcelable.Creator<ShellResult> {
            override fun createFromParcel(parcel: Parcel): ShellResult {
                val code = parcel.readInt()
                val out = ByteArray(parcel.readInt())
                val err = ByteArray(parcel.readInt())
                if (out.isNotEmpty() || err.isNotEmpty()) {
                    SharedMemory.CREATOR.createFromParcel(parcel).use { memory ->
                        val buffer = memory.mapReadOnly()
                        try {
                            buffer.get(out).get(err)
                        } finally {
                            SharedMemory.unmap(buffer)
                        }
                    }
                }
                return ShellResult(code, out.decodeToString(), err.decodeToString())
            }

            override fun newArray(size: Int) = arrayOfNulls<ShellResult>(size)
        }
    }
}
