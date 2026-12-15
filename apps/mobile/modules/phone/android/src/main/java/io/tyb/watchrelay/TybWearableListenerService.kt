package io.tyb.watchrelay

import android.content.Context
import android.util.Log
import com.google.android.gms.common.api.GoogleApi
import com.google.android.gms.wearable.DataClient
import com.google.android.gms.wearable.DataEvent
import com.google.android.gms.wearable.DataEventBuffer
import com.google.android.gms.wearable.DataItem
import com.google.android.gms.wearable.MessageEvent
import com.google.android.gms.wearable.Wearable
import com.google.android.gms.wearable.WearableListenerService
import org.json.JSONObject

/**
 * Receives Wearable Data Layer traffic from the TYB watch app and forwards it
 * to the JS runtime through [TybWatchRelayModule]. Declared in the main app
 * manifest by the `withTybWatch` config plugin, so the phone app can be woken
 * by reliable score data items even when it is not in the foreground.
 */
class TybWearableListenerService : WearableListenerService() {
  override fun onMessageReceived(messageEvent: MessageEvent) {
    super.onMessageReceived(messageEvent)
    val path = messageEvent.path ?: return
    val payload = runCatching {
      JSONObject(String(messageEvent.data ?: ByteArray(0), Charsets.UTF_8))
    }.getOrElse { JSONObject() }

    Log.d("TybWatchRelay", "onMessageReceived: $path")
    val module = TybWatchRelayModule.current
    if (module != null) {
      module.routeMessage(path, payload)
    } else {
      // JS runtime not active — buffered by the module when it activates.
      Log.d("TybWatchRelay", "module not active, dropping interactive $path (score data items are buffered by DataClient)")
    }
  }

  override fun onDataChanged(dataEvents: DataEventBuffer) {
    super.onDataChanged(dataEvents)
    for (dataEvent in dataEvents) {
      if (dataEvent.type != DataEvent.TYPE_CHANGED) continue
      val item = dataEvent.dataItem ?: continue
      val path = item.uri.path ?: continue
      val dataMap = com.google.android.gms.wearable.DataMapItem.fromDataItem(item).dataMap

      Log.d("TybWatchRelay", "onDataChanged: $path")
      val module = TybWatchRelayModule.current
      if (module != null) {
        module.routeDataItem(path, dataMap)
      }
    }
  }
}
