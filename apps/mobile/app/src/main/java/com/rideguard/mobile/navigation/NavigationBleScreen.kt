package com.rideguard.mobile.navigation

import android.bluetooth.BluetoothAdapter
import android.content.Intent
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle

@Composable fun NavigationBleScreen(onBack: () -> Unit) {
    val context=LocalContext.current
    val client=remember { NavigationBleClient(context) }
    val state by client.state.collectAsStateWithLifecycle()
    val owner=LocalLifecycleOwner.current
    val permissions=rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        client.message(if(client.permitted()) "Đã cấp quyền; bấm Quét gương" else "Quyền bị từ chối; cấp quyền trong Cài đặt ứng dụng rồi quét lại")
    }
    val enable=rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { client.message("Bấm Quét gương để kiểm tra Bluetooth") }
    DisposableEffect(client,owner) {
        val observer=LifecycleEventObserver { _,event -> if(event==Lifecycle.Event.ON_STOP) client.disconnect() }
        owner.lifecycle.addObserver(observer)
        onDispose { owner.lifecycle.removeObserver(observer); client.close() }
    }
    BackHandler { onBack() }
    Surface(Modifier.fillMaxSize()) {
        Column(Modifier.safeDrawingPadding().verticalScroll(rememberScrollState()).padding(20.dp),verticalArrangement=Arrangement.spacedBy(12.dp)) {
            TextButton(onClick=onBack) { Text("Quay lại RideGuard") }
            Text("Kết nối Bluetooth",style=MaterialTheme.typography.headlineMedium)
            Text("Thử chỉ đường · Dữ liệu thử. Không cần đăng nhập, Internet hoặc bind tài khoản. Chỉ ESP32 nhận và trả ACK; chưa điều khiển HUD.")
            Text(state.message,style=MaterialTheme.typography.titleMedium)
            OutlinedButton(onClick={ permissions.launch(client.permissions()) }) { Text("Cấp quyền Bluetooth / quét BLE") }
            Text("Android 11 trở xuống cần quyền và dịch vụ vị trí để quét BLE; không lấy vị trí để giả lập chỉ đường.",style=MaterialTheme.typography.bodySmall)
            OutlinedButton(onClick={
                if(!client.permitted()) permissions.launch(client.permissions())
                else try { enable.launch(Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE)) } catch (_: RuntimeException) { client.message("Không hỗ trợ Bluetooth; kiểm tra thiết bị") }
            }) { Text("Bật Bluetooth") }
            Button(onClick={ if(client.permitted()) client.scan() else permissions.launch(client.permissions()) },enabled=!state.scanning) { Text("Quét gương") }
            state.mirrors.forEach { mirror -> OutlinedButton(onClick={client.connect(mirror)},enabled=!state.ready) { Text("${mirror.name} · ${mirror.address}") } }
            OutlinedButton(onClick={client.disconnect()}) { Text("Ngắt kết nối") }
            Text("Thử chỉ đường",style=MaterialTheme.typography.titleLarge)
            listOf(Triple("Rẽ trái · 50 m",Maneuver.LEFT,50),Triple("Rẽ phải · 120 m",Maneuver.RIGHT,120),Triple("Đi thẳng · 300 m",Maneuver.STRAIGHT,300),Triple("Kết thúc",Maneuver.END,0)).forEach { (label,maneuver,meters) ->
                Button(onClick={client.submit(NavigationInstruction(maneuver,meters))},enabled=state.ready && state.result!=NavigationExchange.Result.SENDING) { Text(label) }
            }
            if(state.lastCommand.isNotEmpty()) Text("Gói gửi: ${state.lastCommand}")
            Text(when(state.result) {
                NavigationExchange.Result.IDLE -> "Chưa gửi chỉ dẫn"
                NavigationExchange.Result.SENDING -> "Đang gửi · sequence ${state.sequence}"
                NavigationExchange.Result.RECEIVED -> "ESP32 đã nhận · ACK A,${state.sequence}"
                NavigationExchange.Result.UNCONFIRMED -> "Chưa nhận xác nhận · sequence ${state.sequence}"
                NavigationExchange.Result.REJECTED -> "ESP32 từ chối lệnh · sequence ${state.sequence}"
            })
            Text("Rời màn hình hoặc đưa app xuống nền sẽ ngắt BLE và bỏ lệnh đang chờ. Kết nối lại bằng cách quét và chọn gương. Chỉ kết nối bo bạn sở hữu; demo chưa có pairing/mã hóa.",style=MaterialTheme.typography.bodySmall)
        }
    }
}
