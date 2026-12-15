package io.tyb.golfapp.wear

import android.content.Context
import android.util.Log
import com.google.android.gms.wearable.DataClient
import com.google.android.gms.wearable.DataMap
import com.google.android.gms.wearable.MessageClient
import com.google.android.gms.wearable.Node
import com.google.android.gms.wearable.PutDataMapRequest
import com.google.android.gms.wearable.Wearable
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.tasks.await
import org.json.JSONArray
import org.json.JSONObject

/**
 * Wearable Data Layer client for the TYB watch app.
 *
 * The watch never talks to the backend. Scores are sent as reliable data items
 * (the system queues and redelivers them while the phone is away), location is
 * latest-wins, and interactive requests use messages. Inbound phone traffic is
 * delivered through [PhoneListenerService].
 */
object WearDataClient {
  private const val TAG = "TybWear"

  // Paths mirror io.tyb.watchrelay.TybWatchRelayModule on the phone.
  private const val PATH_LOCATION = "/tyb/location"
  private const val PATH_HOLE_ENTERED = "/tyb/hole_entered"
  private const val PATH_JOIN_ROUND = "/tyb/join_round"
  private const val PATH_SYNC_STATUS = "/tyb/sync_status"
  private const val PATH_ROUND_SUMMARY = "/tyb/round_summary"
  private const val PATH_SCORE = "/tyb/score"
  private const val PATH_SCORE_ACK = "/tyb/score_ack"
  private const val PATH_ROUND_CONFIG = "/tyb/round_config"
  private const val PATH_HOLE = "/tyb/hole"
  private const val PATH_LOCATION_CONFIG = "/tyb/location_config"
  private const val PATH_SUMMARY = "/tyb/summary"
  private const val PATH_PING = "/tyb/ping"
  private const val PATH_START_ROUND = "/tyb/start_round"
  private const val PATH_OPEN_ROUND = "/tyb/open_round"
  private const val PATH_HISTORY_REQUEST = "/tyb/history_request"
  private const val PATH_QR_REQUEST = "/tyb/qr_request"
  private const val PATH_QR_PASSES = "/tyb/qr_passes"
  private const val PATH_HISTORY = "/tyb/history"
  private const val PATH_QR = "/tyb/qr"
  private const val PATH_TEE_COUNTDOWN = "/tyb/tee_countdown"
  private const val PATH_CREATE_ROUND_OPTIONS_REQUEST = "/tyb/create_round_options_request"
  private const val PATH_CREATE_ROUND_REQUEST = "/tyb/create_round_request"
  private const val PATH_CREATE_ROUND_OPTIONS = "/tyb/create_round_options"
  private const val PATH_CREATE_ROUND_ERROR = "/tyb/create_round_error"

  private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
  private var appContext: Context? = null

  private var lastAckLocalId: String? = null

  /** Cached payload for a round creation request that was queued because the
   *  phone was unreachable. Sent to the phone once it reconnects. */
  private var pendingRoundRequest: JSONObject? = null

  fun init(context: Context) {
    if (appContext == null) {
      appContext = context.applicationContext
    }
  }

  // ---------------------------------------------------------------------
  // Outbound (watch -> phone)
  // ---------------------------------------------------------------------

  fun sendJoinRound() {
    sendMessage(PATH_JOIN_ROUND, JSONObject())
  }

  fun sendScore(roundId: String, accountId: String, holeNumber: Int, strokes: Int) {
    val localId = java.util.UUID.randomUUID().toString()
    val payload = JSONObject()
      .put("localId", localId)
      .put("roundId", roundId)
      .put("accountId", accountId)
      .put("holeNumber", holeNumber)
      .put("strokes", strokes)
      .put("sentAt", java.time.Instant.now().toString())
    putDataItem(PATH_SCORE, payload)
    WatchState.onScoreAck(localId, ok = false)
  }

  fun sendLocation(roundId: String, playerId: String, lat: Double, lng: Double, accuracy: Double) {
    val payload = JSONObject()
      .put("roundId", roundId)
      .put("playerId", playerId)
      .put("lat", lat)
      .put("lng", lng)
      .put("accuracy", accuracy)
    putDataItem(PATH_LOCATION, payload)
  }

  fun sendHoleEntered(roundId: String, playerId: String, holeNumber: Int) {
    val payload = JSONObject()
      .put("roundId", roundId)
      .put("playerId", playerId)
      .put("holeNumber", holeNumber)
    sendMessage(PATH_HOLE_ENTERED, payload)
  }

  fun sendSyncStatus(status: String, pending: Int) {
    val payload = JSONObject().put("status", status).put("pending", pending)
    sendMessage(PATH_SYNC_STATUS, payload)
  }

  fun sendRoundSummary(summary: JSONObject) {
    putDataItem(PATH_ROUND_SUMMARY, summary)
  }

  fun sendStartRound() {
    sendMessage(PATH_START_ROUND, JSONObject())
  }

  fun sendOpenRound(roundId: String) {
    sendMessage(PATH_OPEN_ROUND, JSONObject().put("roundId", roundId))
  }

  fun sendHistoryRequest() {
    sendMessage(PATH_HISTORY_REQUEST, JSONObject())
  }

  fun sendQrRequest() {
    sendMessage(PATH_QR_REQUEST, JSONObject())
  }

  fun sendCreateRoundOptionsRequest() {
    // Use putDataItem for reliable delivery — sendMessage silently drops when
    // the phone isn't reachable, leaving the user stuck on "Starting…".
    putDataItem(PATH_CREATE_ROUND_OPTIONS_REQUEST, JSONObject())
  }

  fun sendCreateRoundRequest(
    grouping: String,
    scoringFormat: String,
    holeType: String,
    startingHole: Int,
    teeColor: String,
    playerIds: List<String>
  ) {
    val payload = JSONObject()
      .put("grouping", grouping)
      .put("scoringFormat", scoringFormat)
      .put("holeType", holeType)
      .put("startingHole", startingHole)
      .put("teeColor", teeColor)
      .put("playerIds", org.json.JSONArray(playerIds))
    sendMessage(PATH_CREATE_ROUND_REQUEST, payload)
  }

  /** Queue the round creation request so it can be sent when the phone
   *  reconnects. Called by [MainActivity] when creating a local round. */
  fun queueRoundForSync(
    grouping: String,
    scoringFormat: String,
    holeType: String,
    startingHole: Int,
    teeColor: String,
    playerIds: List<String>,
    playerNames: List<String>
  ) {
    pendingRoundRequest = JSONObject()
      .put("grouping", grouping)
      .put("scoringFormat", scoringFormat)
      .put("holeType", holeType)
      .put("startingHole", startingHole)
      .put("teeColor", teeColor)
      .put("playerIds", org.json.JSONArray(playerIds))
      .put("playerNames", org.json.JSONArray(playerNames))
  }

  /** Check whether any phone nodes are currently reachable. */
  suspend fun isPhoneReachable(): Boolean {
    return phoneNodes().isNotEmpty()
  }

  /** Flush any pending round creation request to the phone. Called when
   *  phone connectivity is restored. */
  fun flushPendingRoundRequest() {
    val pending = pendingRoundRequest ?: return
    pendingRoundRequest = null
    sendMessage(PATH_CREATE_ROUND_REQUEST, pending)
    Log.i(TAG, "Flushed pending round creation request to phone")
  }

  // ---------------------------------------------------------------------
  // Inbound (phone -> watch)
  // ---------------------------------------------------------------------

  internal fun handleMessage(path: String, payload: JSONObject) {
    when (path) {
      PATH_ROUND_CONFIG -> {
        val config = parseRoundConfig(payload)
        if (config != null) {
          WatchState.applyConfig(config)
          sendSyncStatus("synced", 0)
          // Phone has reconnected — flush any queued round creation request
          flushPendingRoundRequest()
        }
      }
      PATH_HOLE -> {
        val hole = payload.optInt("holeNumber", -1)
        if (hole > 0) WatchState.onHoleChanged(hole)
      }
      PATH_SYNC_STATUS -> {
        WatchState.onSyncStatus(payload.optString("status", "offline"), payload.optInt("pending", 0))
      }
      PATH_LOCATION_CONFIG -> {
        WatchState.onLocationConfig(
          payload.optBoolean("enabled", false),
          payload.optDouble("intervalSeconds", 20.0)
        )
      }
      PATH_SUMMARY -> {
        WatchState.onSummaryAck()
      }
      PATH_PING -> {
        sendMessage(PATH_PING, JSONObject().put("pong", true))
      }
      PATH_SCORE_ACK -> {
        val localId = payload.optString("localId")
        WatchState.onScoreAck(localId, payload.optBoolean("ok", false))
      }
      PATH_SCORE -> {
        val playerId = payload.optString("accountId")
        val hole = payload.optInt("holeNumber", -1)
        val strokes = payload.optInt("strokes", -1)
        if (playerId.isNotEmpty() && hole > 0 && strokes > 0) {
          WatchState.onRemoteScore(playerId, hole, strokes)
        }
      }
      PATH_HISTORY -> WatchState.onHistory(payload)
      PATH_QR -> WatchState.onQr(payload)
      PATH_QR_PASSES -> WatchState.onQrPasses(payload)
      PATH_TEE_COUNTDOWN -> WatchState.onTeeCountdown(payload)
      PATH_CREATE_ROUND_OPTIONS -> WatchState.onCreateRoundOptions(payload)
      PATH_CREATE_ROUND_ERROR -> WatchState.onCreateRoundError(payload.optString("message", "Couldn't create the round"))
    }
  }

  internal fun handleDataItem(path: String, dataMap: DataMap) {
    val json = JSONObject()
    for (key in dataMap.keySet()) {
      val value = dataMap.get(key) ?: continue
      json.put(key, value.toString())
    }
    handleMessage(path, json)
  }

  private fun parseRoundConfig(json: JSONObject): RoundConfig? = try {
    val holes = json.optJSONArray("holes") ?: JSONArray()
    val holeList = buildList {
      for (i in 0 until holes.length()) {
        val h = holes.getJSONObject(i)
        add(
          WatchHole(
            index = h.optInt("index", i + 1),
            par = if (h.has("par")) h.optInt("par") else null,
            yards = if (h.has("yards")) h.optInt("yards") else null,
            lat = if (h.has("lat")) h.optDouble("lat") else null,
            lng = if (h.has("lng")) h.optDouble("lng") else null,
            radiusMeters = if (h.has("radiusMeters")) h.optDouble("radiusMeters") else null
          )
        )
      }
    }
    val players = buildList {
      val arr = json.optJSONArray("players") ?: JSONArray()
      for (i in 0 until arr.length()) {
        val p = arr.getJSONObject(i)
        add(WatchPlayer(p.optString("golferId"), p.optString("name"), p.optInt("index", i), p.optString("grade")))
      }
    }
    RoundConfig(
      roundId = json.optString("roundId"),
      name = json.optString("name"),
      format = json.optString("format"),
      hole = json.optInt("hole", 1),
      holes = holeList,
      players = players,
      startedAt = json.optString("startedAt"),
      locationOptIn = json.optBoolean("locationOptIn", false)
    )
  } catch (e: Exception) {
    Log.w(TAG, "Failed to parse round config", e)
    null
  }

  // ---------------------------------------------------------------------
  // Low-level send
  // ---------------------------------------------------------------------

  private suspend fun phoneNodes(): List<Node> =
    try {
      val context = appContext ?: return emptyList()
      Wearable.getNodeClient(context).connectedNodes.await().filter { it.isNearby || it.id.isNotEmpty() }
    } catch (e: Exception) {
      emptyList()
    }

  private fun sendMessage(path: String, payload: JSONObject) {
    val context = appContext ?: return
    val bytes = payload.toString().toByteArray(Charsets.UTF_8)
    scope.launch {
      val messageClient: MessageClient = Wearable.getMessageClient(context)
      for (node in phoneNodes()) {
        try {
          messageClient.sendMessage(node.id, path, bytes).await()
        } catch (e: Exception) {
          Log.w(TAG, "sendMessage($path) failed", e)
        }
      }
    }
  }

  private fun putDataItem(path: String, payload: JSONObject) {
    val context = appContext ?: return
    scope.launch {
      try {
        val request = PutDataMapRequest.createWithAutoAppendedId(path)
        val dataMap = request.dataMap
        val keys = payload.keys()
        while (keys.hasNext()) {
          val key = keys.next()
          val value = payload.opt(key)
          if (value != null && value != JSONObject.NULL) {
            when (value) {
              is String -> dataMap.putString(key, value)
              is Int -> dataMap.putInt(key, value)
              is Long -> dataMap.putLong(key, value)
              is Double -> dataMap.putDouble(key, value)
              is Float -> dataMap.putFloat(key, value)
              is Boolean -> dataMap.putBoolean(key, value)
              else -> Unit
            }
          }
        }
        val dataClient: DataClient = Wearable.getDataClient(context)
        dataClient.putDataItem(request.asPutDataRequest()).await()
      } catch (e: Exception) {
        Log.w(TAG, "putDataItem($path) failed", e)
      }
    }
  }
}
