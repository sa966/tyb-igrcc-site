package io.tyb.golfapp.wear

import android.util.Log
import com.google.android.gms.wearable.DataClient
import com.google.android.gms.wearable.DataEvent
import com.google.android.gms.wearable.DataEventBuffer
import com.google.android.gms.wearable.DataMapItem
import com.google.android.gms.wearable.MessageEvent
import com.google.android.gms.wearable.WearableListenerService
import org.json.JSONObject

/**
 * Receives Wearable Data Layer traffic from the paired phone app and forwards
 * it to [WatchState] / [WearDataClient]. Declared in this watch app's manifest.
 */
class PhoneListenerService : WearableListenerService() {
  override fun onMessageReceived(messageEvent: MessageEvent) {
    super.onMessageReceived(messageEvent)
    val path = messageEvent.path ?: return
    val payload = runCatching {
      JSONObject(String(messageEvent.data ?: ByteArray(0), Charsets.UTF_8))
    }.getOrElse { JSONObject() }

    Log.d("TybWear", "onMessageReceived: $path")
    WearDataClient.handleMessage(path, payload)
  }

  override fun onDataChanged(dataEvents: DataEventBuffer) {
    super.onDataChanged(dataEvents)
    for (dataEvent in dataEvents) {
      if (dataEvent.type != DataEvent.TYPE_CHANGED) continue
      val item = dataEvent.dataItem ?: continue
      val path = item.uri.path ?: continue
      val dataMap = DataMapItem.fromDataItem(item).dataMap

      Log.d("TybWear", "onDataChanged: $path")
      WearDataClient.handleDataItem(path, dataMap)
    }
  }
}
