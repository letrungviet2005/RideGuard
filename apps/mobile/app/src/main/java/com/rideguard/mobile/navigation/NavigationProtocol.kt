package com.rideguard.mobile.navigation

enum class Maneuver(val wire: Char) { LEFT('L'), RIGHT('R'), STRAIGHT('S'), END('X') }
data class NavigationInstruction(val maneuver: Maneuver, val distanceMeters: Int) {
    init { require(distanceMeters in 0..99999); require(maneuver != Maneuver.END || distanceMeters == 0) }
}
object NavigationProtocol {
    const val SERVICE = "b7631000-4c6f-4a90-9f78-36ebfc170001"
    const val RX = "b7631001-4c6f-4a90-9f78-36ebfc170001"
    const val TX = "b7631002-4c6f-4a90-9f78-36ebfc170001"
    fun encode(seq: Int, instruction: NavigationInstruction): ByteArray {
        require(seq in 1..65535)
        return "N,$seq,${instruction.maneuver.wire},${instruction.distanceMeters}".toByteArray(Charsets.US_ASCII)
    }
    data class Reply(val seq: Int, val error: String? = null)
    fun decode(bytes: ByteArray): Reply? {
        if (bytes.size > 20 || bytes.any { it.toInt() !in 32..126 }) return null
        val match = Regex("^(A|E),([1-9][0-9]{0,4}|0)(?:,(FMT|SEQ))?$").matchEntire(bytes.toString(Charsets.US_ASCII)) ?: return null
        val seq = match.groupValues[2].toInt()
        if (seq > 65535) return null
        val error = match.groupValues[3].ifEmpty { null }
        if ((match.groupValues[1] == "E") != (error != null) || (error == null && seq == 0)) return null
        return Reply(seq,error)
    }
}

/** Pure state machine: write success alone is not an ESP32 acknowledgement. No pending queue. */
class NavigationExchange {
    enum class Result { IDLE, SENDING, RECEIVED, UNCONFIRMED, REJECTED }
    var sequence = 0; private set
    var result = Result.IDLE; private set
    private var deadline = 0L
    private var written = false
    private var reply: NavigationProtocol.Reply? = null
    fun begin(now: Long): Int? {
        if (result == Result.SENDING || sequence == 65535) return null
        sequence++; result = Result.SENDING; deadline = now + 5000; written = false; reply = null
        return sequence
    }
    fun writeComplete(success: Boolean) {
        if (result != Result.SENDING) return
        if (!success) result = Result.UNCONFIRMED else { written = true; settle() }
    }
    fun receive(value: ByteArray, now: Long) {
        expire(now)
        val parsed = NavigationProtocol.decode(value) ?: return
        if (result != Result.SENDING || parsed.seq != sequence) return
        reply = parsed; settle()
    }
    private fun settle() {
        if (written && reply != null) result = if (reply!!.error == null) Result.RECEIVED else Result.REJECTED
    }
    fun expire(now: Long) { if (result == Result.SENDING && now >= deadline) result = Result.UNCONFIRMED }
    fun disconnect() { if (result == Result.SENDING) result = Result.UNCONFIRMED }
}
