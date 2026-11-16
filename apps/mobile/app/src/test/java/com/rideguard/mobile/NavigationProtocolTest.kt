package com.rideguard.mobile

import com.rideguard.mobile.navigation.*
import org.junit.Assert.*
import org.junit.Test

class NavigationProtocolTest {
    private fun bytes(s: String)=s.toByteArray(Charsets.US_ASCII)
    @Test fun encodingFitsDefaultAttPayload() {
        assertEquals("N,42,L,50",NavigationProtocol.encode(42,NavigationInstruction(Maneuver.LEFT,50)).toString(Charsets.US_ASCII))
        assertEquals("N,43,R,120",NavigationProtocol.encode(43,NavigationInstruction(Maneuver.RIGHT,120)).toString(Charsets.US_ASCII))
        assertEquals("N,44,S,300",NavigationProtocol.encode(44,NavigationInstruction(Maneuver.STRAIGHT,300)).toString(Charsets.US_ASCII))
        assertEquals("N,45,X,0",NavigationProtocol.encode(45,NavigationInstruction(Maneuver.END,0)).toString(Charsets.US_ASCII))
        assertTrue(NavigationProtocol.encode(65535,NavigationInstruction(Maneuver.STRAIGHT,99999)).size<=20)
    }
    @Test fun invalidInputsAreRejected() {
        for(distance in listOf(-1,100000)) assertThrows(IllegalArgumentException::class.java) { NavigationInstruction(Maneuver.LEFT,distance) }
        assertThrows(IllegalArgumentException::class.java) { NavigationInstruction(Maneuver.END,1) }
        for(seq in listOf(0,65536)) assertThrows(IllegalArgumentException::class.java) { NavigationProtocol.encode(seq,NavigationInstruction(Maneuver.END,0)) }
        for(s in listOf("A,0","A,65536","A,01","A,1\n","A,1,FMT","E,1","E,1,OTHER","A,-1","A,1,A,2")) assertNull(s,NavigationProtocol.decode(bytes(s)))
        assertEquals("FMT",NavigationProtocol.decode(bytes("E,0,FMT"))?.error)
    }
    @Test fun writeSuccessAloneAndWrongSequenceCannotAcknowledge() {
        val x=NavigationExchange(); assertEquals(1,x.begin(0)); x.writeComplete(true)
        x.receive(bytes("A,2"),1); assertEquals(NavigationExchange.Result.SENDING,x.result)
        x.receive(bytes("A,1"),2); assertEquals(NavigationExchange.Result.RECEIVED,x.result)
        x.disconnect(); assertEquals(NavigationExchange.Result.RECEIVED,x.result) // preserve factual last ACK, readiness is cleared separately
    }
    @Test fun notificationBeforeWriteCallbackIsNotLost() {
        val x=NavigationExchange(); x.begin(0); x.receive(bytes("A,1"),1)
        assertEquals(NavigationExchange.Result.SENDING,x.result)
        x.writeComplete(true); assertEquals(NavigationExchange.Result.RECEIVED,x.result)
    }
    @Test fun rapidPressDoesNotQueueOrReuseSequence() {
        val x=NavigationExchange(); x.begin(0); assertNull(x.begin(1))
        x.writeComplete(true); x.receive(bytes("A,1"),2); assertEquals(2,x.begin(3))
        x.receive(bytes("A,1"),4); x.writeComplete(true); assertEquals(NavigationExchange.Result.SENDING,x.result)
    }
    @Test fun timeoutRejectsLateAck() {
        val x=NavigationExchange(); x.begin(0); x.writeComplete(true); x.expire(5000)
        x.receive(bytes("A,1"),5001); assertEquals(NavigationExchange.Result.UNCONFIRMED,x.result)
        val y=NavigationExchange(); y.begin(0); y.writeComplete(true); y.receive(bytes("A,1"),5000)
        assertEquals(NavigationExchange.Result.UNCONFIRMED,y.result)
    }
    @Test fun disconnectAndWriteFailureCannotSucceed() {
        val x=NavigationExchange(); x.begin(0); x.disconnect(); x.receive(bytes("A,1"),1); x.writeComplete(true)
        assertEquals(NavigationExchange.Result.UNCONFIRMED,x.result)
        val y=NavigationExchange(); y.begin(0); y.receive(bytes("A,1"),1); y.writeComplete(false)
        assertEquals(NavigationExchange.Result.UNCONFIRMED,y.result)
    }
    @Test fun matchingErrorRejectsButUnrelatedErrorDoesNot() {
        val x=NavigationExchange(); x.begin(0); x.writeComplete(true); x.receive(bytes("E,2,FMT"),1)
        assertEquals(NavigationExchange.Result.SENDING,x.result)
        x.receive(bytes("E,1,SEQ"),2); assertEquals(NavigationExchange.Result.REJECTED,x.result)
    }
    @Test fun sequenceNeverWrapsWithinConnection() {
        val x=NavigationExchange()
        for(i in 1..65535) { assertEquals(i,x.begin(0)); x.writeComplete(true); x.receive(bytes("A,$i"),1) }
        assertNull(x.begin(2))
    }
}
