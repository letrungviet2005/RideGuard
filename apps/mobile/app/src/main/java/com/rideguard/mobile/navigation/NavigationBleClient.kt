@file:Suppress("DEPRECATION")
package com.rideguard.mobile.navigation

import android.Manifest
import android.annotation.SuppressLint
import android.bluetooth.*
import android.bluetooth.le.*
import android.content.Context
import android.content.pm.PackageManager
import android.location.LocationManager
import android.os.*
import android.provider.Settings
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.util.UUID

data class Mirror(val address: String, val name: String)
data class BleNavigationState(
    val message: String = "Chưa kết nối", val mirrors: List<Mirror> = emptyList(),
    val scanning: Boolean = false, val ready: Boolean = false,
    val result: NavigationExchange.Result = NavigationExchange.Result.IDLE,
    val sequence: Int = 0, val lastCommand: String = ""
)

/** Foreground-only single GATT operation. No backend, persistent queue or auto-connect. */
@SuppressLint("MissingPermission")
class NavigationBleClient(context: Context) {
    private val app = context.applicationContext
    private val handler = Handler(Looper.getMainLooper())
    private val adapter get() = app.getSystemService(BluetoothManager::class.java)?.adapter
    private val mutable = MutableStateFlow(BleNavigationState())
    val state = mutable.asStateFlow()
    private var scanner: BluetoothLeScanner? = null
    private var scanCallback: ScanCallback? = null
    private var gatt: BluetoothGatt? = null
    private var rx: BluetoothGattCharacteristic? = null
    private var exchange = NavigationExchange()
    private var generation = 0
    fun permissions(): Array<String> = if (Build.VERSION.SDK_INT >= 31)
        arrayOf(Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT)
        else arrayOf(Manifest.permission.ACCESS_FINE_LOCATION)
    fun permitted() = permissions().all { app.checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }
    fun message(value: String) { mutable.value = mutable.value.copy(message=value) }
    private fun available(): Boolean {
        if (!permitted()) { message("Thiếu quyền Bluetooth/quét BLE; hãy cấp quyền"); return false }
        if (adapter == null) { message("Máy không hỗ trợ Bluetooth"); return false }
        if (adapter?.isEnabled != true) { message("Bluetooth đang tắt; hãy bật Bluetooth"); return false }
        return true
    }
    fun scan() {
        disconnect()
        if (!available()) return
        val locationEnabled = if(Build.VERSION.SDK_INT >= 28) app.getSystemService(LocationManager::class.java).isLocationEnabled
            else Settings.Secure.getInt(app.contentResolver,Settings.Secure.LOCATION_MODE,0)!=0
        if (Build.VERSION.SDK_INT < 31 && !locationEnabled) {
            message("Android cũ cần bật dịch vụ vị trí để quét BLE; không thu vị trí GPS"); return
        }
        val id = generation
        mutable.value = BleNavigationState(message="Đang quét gương (10 giây)…",scanning=true)
        val callback = object : ScanCallback() {
            override fun onScanResult(type: Int, result: ScanResult) { handler.post {
                if (id != generation || !mutable.value.scanning) return@post
                if (result.scanRecord?.serviceUuids?.contains(ParcelUuid(UUID.fromString(NavigationProtocol.SERVICE))) != true) return@post
                val found = Mirror(result.device.address, result.scanRecord?.deviceName ?: "RideGuard BLE")
                mutable.value = mutable.value.copy(mirrors=(mutable.value.mirrors.filterNot { it.address==found.address }+found))
            } }
            override fun onScanFailed(errorCode: Int) { handler.post { if(id==generation) { stopScan(); message("Quét thất bại ($errorCode); thử lại") } } }
        }
        try {
            scanner = adapter?.bluetoothLeScanner; scanCallback = callback
            scanner?.startScan(listOf(ScanFilter.Builder().setServiceUuid(ParcelUuid(UUID.fromString(NavigationProtocol.SERVICE))).build()), ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(),callback)
            handler.postDelayed({ if(id==generation && mutable.value.scanning) { stopScan(); message(if(mutable.value.mirrors.isEmpty()) "Không tìm thấy gương; kiểm tra nguồn/firmware và quét lại" else "Chọn đúng gương theo tên và địa chỉ") } },10000)
        } catch (_: RuntimeException) { stopScan(); message("Không thể quét; kiểm tra quyền/Bluetooth") }
    }
    private fun stopScan() {
        try { scanCallback?.let { scanner?.stopScan(it) } } catch (_: RuntimeException) { }
        scanCallback=null; scanner=null; mutable.value=mutable.value.copy(scanning=false)
    }
    fun connect(mirror: Mirror) {
        if (mirror !in mutable.value.mirrors) return
        disconnect()
        if (!available()) return
        exchange=NavigationExchange()
        mutable.value=mutable.value.copy(result=NavigationExchange.Result.IDLE,sequence=0,lastCommand="")
        val id=generation
        message("Đang kết nối ${mirror.name} · ${mirror.address}")
        try {
            gatt=adapter?.getRemoteDevice(mirror.address)?.connectGatt(app,false,callback,BluetoothDevice.TRANSPORT_LE)
            handler.postDelayed({ if(id==generation && !mutable.value.ready) fail("Kết nối/đăng ký ACK quá hạn; hãy kết nối lại") },15000)
        } catch (_: RuntimeException) { fail("Không thể kết nối; kiểm tra quyền/Bluetooth") }
    }
    private val callback = object : BluetoothGattCallback() {
        private fun current(g: BluetoothGatt, action: () -> Unit) { handler.post { if(g === gatt) try { action() } catch (_: RuntimeException) { fail("Lỗi Bluetooth; hãy kết nối lại") } } }
        override fun onConnectionStateChange(g: BluetoothGatt, status: Int, newState: Int) = current(g) {
            if(status!=BluetoothGatt.GATT_SUCCESS || newState==BluetoothProfile.STATE_DISCONNECTED) fail("Đã mất kết nối; chỉ dẫn chưa được xác nhận không được coi là đã nhận")
            else if(newState==BluetoothProfile.STATE_CONNECTED) { message("Đang tìm dịch vụ…"); if(!g.discoverServices()) fail("Không thể tìm dịch vụ") }
        }
        override fun onServicesDiscovered(g: BluetoothGatt,status: Int) = current(g) {
            val service=g.getService(UUID.fromString(NavigationProtocol.SERVICE))
            val input=service?.getCharacteristic(UUID.fromString(NavigationProtocol.RX))
            val output=service?.getCharacteristic(UUID.fromString(NavigationProtocol.TX))
            val cccd=output?.getDescriptor(UUID.fromString("00002902-0000-1000-8000-00805f9b34fb"))
            if(status!=0 || input==null || output==null || cccd==null || input.properties and BluetoothGattCharacteristic.PROPERTY_WRITE==0 || output.properties and BluetoothGattCharacteristic.PROPERTY_NOTIFY==0) {
                fail("Gương không có đúng RX/TX/Notify của demo"); return@current
            }
            rx=input
            if(!g.setCharacteristicNotification(output,true)) { fail("Không thể bật nhận ACK"); return@current }
            message("Đang đăng ký ACK…")
            val started=if(Build.VERSION.SDK_INT>=33) g.writeDescriptor(cccd,BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE)==BluetoothStatusCodes.SUCCESS
                else { cccd.value=BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE; g.writeDescriptor(cccd) }
            if(!started) fail("Không thể đăng ký ACK")
        }
        override fun onDescriptorWrite(g: BluetoothGatt,d: BluetoothGattDescriptor,status: Int) = current(g) {
            if(d.characteristic.uuid!=UUID.fromString(NavigationProtocol.TX)) return@current
            if(status!=0) fail("Đăng ký ACK bị từ chối") else mutable.value=mutable.value.copy(ready=true,message="Sẵn sàng · RX Write + TX Notify")
        }
        override fun onCharacteristicWrite(g: BluetoothGatt,c: BluetoothGattCharacteristic,status: Int) = current(g) {
            if(c.uuid!=UUID.fromString(NavigationProtocol.RX)) return@current
            exchange.expire(SystemClock.elapsedRealtime()); exchange.writeComplete(status==0); sync()
            if(status!=0) fail("GATT write thất bại; chưa có xác nhận")
            else if(exchange.result==NavigationExchange.Result.UNCONFIRMED) fail("ACK quá hạn; kết nối lại trước khi gửi tiếp")
        }
        override fun onCharacteristicChanged(g: BluetoothGatt,c: BluetoothGattCharacteristic,value: ByteArray) = received(g,c,value.copyOf())
        override fun onCharacteristicChanged(g: BluetoothGatt,c: BluetoothGattCharacteristic) = received(g,c,c.value?.copyOf() ?: byteArrayOf())
        private fun received(g: BluetoothGatt,c: BluetoothGattCharacteristic,value: ByteArray) = current(g) {
            if(c.uuid!=UUID.fromString(NavigationProtocol.TX)) return@current
            exchange.receive(value,SystemClock.elapsedRealtime()); sync()
            if(exchange.result==NavigationExchange.Result.UNCONFIRMED) fail("ACK quá hạn; kết nối lại trước khi gửi tiếp")
        }
    }
    /** Maps adapter must call this same entry point; no Android Intent/notification scraping. */
    fun submit(instruction: NavigationInstruction) {
        if(!mutable.value.ready || !available()) return
        val current=gatt ?: return
        val characteristic=rx ?: return
        val seq=exchange.begin(SystemClock.elapsedRealtime()) ?: run {
            if(exchange.sequence==65535) message("Đã hết sequence trong phiên; ngắt và kết nối lại")
            return
        }
        val bytes=NavigationProtocol.encode(seq,instruction)
        mutable.value=mutable.value.copy(lastCommand=bytes.toString(Charsets.US_ASCII)); sync()
        try {
            val started=if(Build.VERSION.SDK_INT>=33) current.writeCharacteristic(characteristic,bytes,BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT)==BluetoothStatusCodes.SUCCESS
                else { characteristic.writeType=BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT; characteristic.value=bytes; current.writeCharacteristic(characteristic) }
            if(!started) { exchange.writeComplete(false); sync(); fail("Không gửi được; hãy kết nối lại"); return }
            val id=generation
            handler.postDelayed({ if(id==generation && exchange.sequence==seq && exchange.result==NavigationExchange.Result.SENDING) {
                exchange.expire(SystemClock.elapsedRealtime()); sync(); fail("Chưa nhận xác nhận sau 5 giây; kết nối lại trước khi gửi tiếp")
            } },5000)
        } catch (_: RuntimeException) { fail("Không gửi được; kiểm tra quyền/Bluetooth") }
    }
    private fun sync() { mutable.value=mutable.value.copy(result=exchange.result,sequence=exchange.sequence) }
    private fun fail(reason: String) { disconnect(); message(reason) }
    fun disconnect() {
        generation++; stopScan(); exchange.disconnect(); sync()
        val old=gatt; gatt=null; rx=null
        try { old?.disconnect(); old?.close() } catch (_: RuntimeException) { }
        mutable.value=mutable.value.copy(ready=false,message="Đã ngắt kết nối")
    }
    fun close() { disconnect(); handler.removeCallbacksAndMessages(null) }
}
