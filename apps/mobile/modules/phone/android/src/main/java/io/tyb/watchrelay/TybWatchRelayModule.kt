package io.tyb.watchrelay

import android.content.Context
import android.util.Log
import com.google.android.gms.wearable.DataClient
import com.google.android.gms.wearable.DataMap
import com.google.android.gms.wearable.MessageClient
import com.google.android.gms.wearable.Node
import com.google.android.gms.wearable.PutDataMapRequest
import com.google.android.gms.wearable.Wearable
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.tasks.await
import org.json.JSONObject

/**
 * Phone-relay bridge for the TYB Wear OS companion app.
 *
 * The watch never talks to the backend directly. Wearable Data Layer messages
 * from the watch land in [TybWearableListenerService] and are re-emitted as JS
 * events through this module; the JS relay (`src/lib/watch-relay.ts`) does the
 * real network/auth work using the same API client and WebSocket channel as
 * the phone screens.
 *
 * Message paths mirror the iOS WatchConnectivity protocol:
 *   watch -> phone: /tyb/location, /tyb/hole_entered, /tyb/join_round,
 *                   /tyb/sync_status, /tyb/round_summary (messages)
 *   watch -> phone: /tyb/score (reliable data item)
 *   phone -> watch: /tyb/round_config, /tyb/score_ack, /tyb/sync_status,
 *                   /tyb/hole, /tyb/location_config, /tyb/summary, /tyb/ping
 */
class TybWatchRelayModule : Module() {
  companion object {
    private const val TAG = "TybWatchRelay"

    const val PATH_LOCATION = "/tyb/location"
    const val PATH_HOLE_ENTERED = "/tyb/hole_entered"
    const val PATH_JOIN_ROUND = "/tyb/join_round"
    const val PATH_SYNC_STATUS = "/tyb/sync_status"
    const val PATH_ROUND_SUMMARY = "/tyb/round_summary"
    const val PATH_SCORE = "/tyb/score"
    const val PATH_SCORE_ACK = "/tyb/score_ack"
    const val PATH_ROUND_CONFIG = "/tyb/round_config"
    const val PATH_HOLE = "/tyb/hole"
    const val PATH_LOCATION_CONFIG = "/tyb/location_config"
    const val PATH_SUMMARY = "/tyb/summary"
    const val PATH_PING = "/tyb/ping"
    const val PATH_START_ROUND = "/tyb/start_round"
    const val PATH_OPEN_ROUND = "/tyb/open_round"
    const val PATH_HISTORY_REQUEST = "/tyb/history_request"
    const val PATH_QR_REQUEST = "/tyb/qr_request"
    const val PATH_HISTORY = "/tyb/history"
    const val PATH_QR = "/tyb/qr"
    const val PATH_QR_PASSES = "/tyb/qr_passes"
    const val PATH_TEE_COUNTDOWN = "/tyb/tee_countdown"
    const val PATH_CREATE_ROUND_OPTIONS_REQUEST = "/tyb/create_round_options_request"
    const val PATH_CREATE_ROUND_REQUEST = "/tyb/create_round_request"
    const val PATH_CREATE_ROUND_OPTIONS = "/tyb/create_round_options"
    const val PATH_CREATE_ROUND_ERROR = "/tyb/create_round_error"

    /** Live module instance so the listener service can forward events to JS. */
    @Volatile
    var current: TybWatchRelayModule? = null
  }

  private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

  private val context: Context
    get() = appContext.reactContext
      ?: appContext.currentActivity
      ?: throw IllegalStateException("React context not available")

  override fun definition() = ModuleDefinition {
    Name("TybWatchRelay")

    Events(
      "onScore",
      "onLocationUpdate",
      "onHoleEntered",
      "onJoinRound",
      "onSyncStatus",
      "onRoundSummary",
      "onStartRound",
      "onOpenRound",
      "onHistoryRequest",
      "onQrRequest",
      "onCreateRoundOptionsRequest",
      "onCreateRoundRequest"
    )

    AsyncFunction("activate") {
      current = this@TybWatchRelayModule
    }

    AsyncFunction("sendRoundConfig") { config: Map<String, Any?> ->
      sendToWatch(PATH_ROUND_CONFIG, config)
    }

    AsyncFunction("sendScoreAck") { payload: Map<String, Any?> ->
      putDataItem(PATH_SCORE_ACK, payload)
    }

    AsyncFunction("sendScore") { payload: Map<String, Any?> ->
      sendToWatch(PATH_SCORE, payload)
    }

    AsyncFunction("sendSyncStatus") { payload: Map<String, Any?> ->
      sendToWatch(PATH_SYNC_STATUS, payload)
    }

    AsyncFunction("sendHole") { payload: Map<String, Any?> ->
      sendToWatch(PATH_HOLE, payload)
    }

    AsyncFunction("sendSummary") { payload: Map<String, Any?> ->
      sendToWatch(PATH_SUMMARY, payload)
    }

    AsyncFunction("sendLocationConfig") { payload: Map<String, Any?> ->
      sendToWatch(PATH_LOCATION_CONFIG, payload)
    }

    AsyncFunction("sendHistory") { payload: Map<String, Any?> ->
      sendToWatch(PATH_HISTORY, payload)
    }

    AsyncFunction("sendQr") { payload: Map<String, Any?> ->
      sendToWatch(PATH_QR, payload)
    }

    AsyncFunction("sendQrPasses") { payload: Map<String, Any?> ->
      sendToWatch(PATH_QR_PASSES, payload)
    }

    AsyncFunction("sendTeeCountdown") { payload: Map<String, Any?> ->
      sendToWatch(PATH_TEE_COUNTDOWN, payload)
    }

    AsyncFunction("sendCreateRoundOptions") { payload: Map<String, Any?> ->
      sendToWatch(PATH_CREATE_ROUND_OPTIONS, payload)
    }

    AsyncFunction("sendCreateRoundError") { payload: Map<String, Any?> ->
      sendToWatch(PATH_CREATE_ROUND_ERROR, payload)
    }

    AsyncFunction("stop") {
      current = null
    }

    OnCreate {
      current = this@TybWatchRelayModule
    }

    OnDestroy {
      current = null
    }
  }

  // ---------------------------------------------------------------------
  // Inbound: called by TybWearableListenerService
  // ---------------------------------------------------------------------

  internal fun routeMessage(path: String, payload: JSONObject) {
    val body = payload.asMap()
    when (path) {
      PATH_SCORE -> emit("onScore", body)
      PATH_LOCATION -> emit("onLocationUpdate", body)
      PATH_HOLE_ENTERED -> emit("onHoleEntered", body)
      PATH_JOIN_ROUND -> emit("onJoinRound", body)
      PATH_SYNC_STATUS -> emit("onSyncStatus", body)
      PATH_ROUND_SUMMARY -> emit("onRoundSummary", body)
      PATH_START_ROUND -> emit("onStartRound", body)
      PATH_OPEN_ROUND -> emit("onOpenRound", body)
      PATH_HISTORY_REQUEST -> emit("onHistoryRequest", body)
      PATH_QR_REQUEST -> emit("onQrRequest", body)
      PATH_CREATE_ROUND_OPTIONS_REQUEST -> emit("onCreateRoundOptionsRequest", body)
      PATH_CREATE_ROUND_REQUEST -> emit("onCreateRoundRequest", body)
      PATH_PING -> sendToWatch(PATH_PING, mapOf("pong" to true))
    }
  }

  internal fun routeDataItem(path: String, dataMap: DataMap) {
    when (path) {
      PATH_SCORE -> {
        val body = dataMap.asMap()
        emit("onScore", body)
        // No ack here. The real ack comes from JS's "sendScoreAck" (above)
        // only after client().recordScores() actually resolves/rejects — an
        // immediate ack here would tell the watch a score is synced before
        // the backend has confirmed it, which can silently lose a stroke on
        // a failed write.
      }
    }
  }

  private fun emit(event: String, body: Map<String, Any?>) {
    try {
      sendEvent(event, body)
    } catch (e: Exception) {
      Log.w(TAG, "JS not ready for $event", e)
    }
  }

  // ---------------------------------------------------------------------
  // Outbound (phone -> watch)
  // ---------------------------------------------------------------------

  private suspend fun connectedNodes(): List<Node> =
    try {
      Wearable.getNodeClient(context).connectedNodes.await()
    } catch (e: Exception) {
      emptyList()
    }

  private fun sendToWatch(path: String, payload: Map<String, Any?>) {
    scope.launch {
      val messageClient: MessageClient = Wearable.getMessageClient(context)
      val bytes = JSONObject(cleanForJson(payload)).toString().toByteArray(Charsets.UTF_8)
      for (node in connectedNodes()) {
        try {
          messageClient.sendMessage(node.id, path, bytes).await()
        } catch (e: Exception) {
          Log.w(TAG, "sendMessage($path) failed", e)
        }
      }
    }
  }

  private fun putDataItem(path: String, payload: Map<String, Any?>) {
    scope.launch {
      try {
        val request = PutDataMapRequest.createWithAutoAppendedId(path)
        val dataMap = request.dataMap
        for ((key, value) in payload) {
          if (value != null) dataMap.putValue(key, value)
        }
        val dataClient: DataClient = Wearable.getDataClient(context)
        dataClient.putDataItem(request.asPutDataRequest()).await()
      } catch (e: Exception) {
        Log.w(TAG, "putDataItem($path) failed", e)
      }
    }
  }

  private fun DataMap.putValue(key: String, value: Any) {
    when (value) {
      is String -> putString(key, value)
      is Int -> putInt(key, value)
      is Long -> putLong(key, value)
      is Double -> putDouble(key, value)
      is Float -> putFloat(key, value)
      is Boolean -> putBoolean(key, value)
      else -> Unit
    }
  }

  private fun cleanForJson(map: Map<String, Any?>): Map<String, Any?> =
    map.mapValues { (_, v) -> if (v is Map<*, *> || v is List<*>) v else v }
}

private fun JSONObject.asMap(): Map<String, Any?> {
  val out = HashMap<String, Any?>()
  val keys = keys()
  while (keys.hasNext()) {
    val key = keys.next()
    out[key] = when (val v = opt(key)) {
      is JSONObject -> v.asMap()
      JSONObject.NULL -> null
      else -> v
    }
  }
  return out
}

private fun DataMap.asMap(): Map<String, Any?> {
  val out = HashMap<String, Any?>()
  for (key in keySet()) {
    out[key] = get(key)
  }
  return out
}
