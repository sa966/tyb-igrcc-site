package io.tyb.golfapp.wear

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue

/** Mirror of apps/mobile/src/lib/watch-relay.ts wire contract. */
data class WatchPlayer(
  val golferId: String,
  val name: String,
  val index: Int,
  val grade: String
)

data class WatchHole(
  val index: Int,
  val par: Int?,
  val yards: Int?,
  val lat: Double? = null,
  val lng: Double? = null,
  val radiusMeters: Double? = null
)

data class RoundConfig(
  val roundId: String,
  val name: String,
  val format: String,
  var hole: Int,
  val holes: List<WatchHole>,
  val players: List<WatchPlayer>,
  val startedAt: String,
  val locationOptIn: Boolean
)

/** A single past round from the phone's `/history` payload. */
data class HistoryRound(
  val roundId: String,
  val name: String,
  val date: String,
  val status: String,
  val players: List<String>,
  /** Strokes-to-par for the holes the signed-in golfer has played, oldest
   *  first (e.g. [-1, 0, 1] = birdie, par, bogey). Empty when the phone
   *  couldn't resolve a scorecard for this round yet. */
  val trend: List<Int> = emptyList()
) {
  val isComplete: Boolean get() = status == "complete"
}

/** Starter-check QR pass from the phone's `/qr` payload. */
data class QrPass(val title: String, val url: String, val teeDate: String = "", val teeTime: String = "")

/** Tee-off countdown from the phone's `/tee_countdown` payload. */
data class TeeCountdown(
  val bookingId: String,
  val title: String,
  val teeDate: String,
  val teeTime: String,
  val startsInSeconds: Int
)

/**
 * Single source of truth for the Wear app UI. Updated by [WearDataClient] when
 * the phone pushes a round config or acknowledges a score.
 */
object WatchState {
  private var appContext: Context? = null

  fun init(context: Context) {
    appContext = context.applicationContext
  }

  enum class Screen { MENU, SCORING, HISTORY, QR, COUNTDOWN, CREATE_ROUND }

  var config by mutableStateOf<RoundConfig?>(null)
  var currentPlayerId by mutableStateOf<String?>(null)
  var currentStrokes by mutableStateOf(1)
  var syncStatus by mutableStateOf("offline")
  var pending by mutableStateOf(0)
  var lastHoleEntered by mutableStateOf<Int?>(null)
  var screen by mutableStateOf(Screen.MENU)
  var history by mutableStateOf<List<HistoryRound>>(emptyList())
  var qrPasses by mutableStateOf<List<QrPass>>(emptyList())
  var currentQrIndex by mutableStateOf(0)
  /** @deprecated Use [qrPasses] instead. Kept for backward compat with old single-QR flow. */
  var qr by mutableStateOf<QrPass?>(null)
  var teeCountdown by mutableStateOf<TeeCountdown?>(null)
  var celebrating by mutableStateOf(false)
  var summaryShowing by mutableStateOf(false)
  var summaryStrokes by mutableStateOf(0)
  var summaryToPar by mutableStateOf(0)
  var createRoundSuggestedPlayers by mutableStateOf<List<WatchPlayer>>(emptyList())
  var creatingRound by mutableStateOf(false)
  var createRoundError by mutableStateOf<String?>(null)

  /** "BIRDIE"/"EAGLE" badge text, or null — a per-hole delight moment
   *  distinct from [celebrating] (the end-of-round trophy screen). Cleared
   *  by the UI itself after a short delay (see ScoreEntryView's LaunchedEffect). */
  var holeCelebration by mutableStateOf<String?>(null)
  private var celebratedHole: Int? = null

  /** True when the current round was created locally (phone was unreachable).
   *  The round creation request is queued in [WearDataClient] and will be
   *  synced to the backend once the phone reconnects. */
  var pendingSyncRound by mutableStateOf(false)

  /** Strokes per hole per player; `null` = not played yet. */
  private val scored = mutableMapOf<String, MutableList<Int?>>()

  fun applyConfig(newConfig: RoundConfig) {
    config = newConfig
    if (currentPlayerId == null) currentPlayerId = newConfig.players.firstOrNull()?.golferId
    for (player in newConfig.players) {
      if (scored[player.golferId] == null) {
        scored[player.golferId] = MutableList(newConfig.holes.size) { null }
      }
    }
    syncCurrentStrokes()
    // If the phone pushed a real round (not local), clear pending sync
    if (!newConfig.roundId.startsWith("local_")) {
      pendingSyncRound = false
    }
    if (screen == Screen.MENU || screen == Screen.CREATE_ROUND) {
      creatingRound = false
      screen = Screen.SCORING
    }
    LocationTracker.configure(
      roundId = newConfig.roundId,
      playerId = currentPlayerId,
      holes = newConfig.holes,
      enabled = newConfig.locationOptIn,
      intervalSeconds = 20.0
    )
  }

  fun exitToMenu() {
    screen = Screen.MENU
  }

  fun show(target: Screen) {
    screen = target
  }

  fun onHistory(json: org.json.JSONObject) {
    val arr = json.optJSONArray("rounds") ?: return
    history = buildList {
      for (i in 0 until arr.length()) {
        val item = arr.optJSONObject(i) ?: continue
        add(
          HistoryRound(
            roundId = item.optString("roundId"),
            name = item.optString("name", "Round"),
            date = item.optString("date", ""),
            status = item.optString("status", "active"),
            players = (0 until (item.optJSONArray("players")?.length() ?: 0))
              .mapNotNull { item.optJSONArray("players")?.optString(it) }
          )
        )
      }
    }
    screen = Screen.HISTORY
  }

  fun onQr(json: org.json.JSONObject) {
    val pass = QrPass(
      title = json.optString("title", "Starter pass"),
      url = json.optString("url", "")
    )
    qr = pass
    // Also populate the list for the pager
    qrPasses = listOf(pass)
    currentQrIndex = 0
    screen = Screen.QR
  }

  fun onQrPasses(json: org.json.JSONObject) {
    val arr = json.optJSONArray("passes") ?: org.json.JSONArray()
    val now = java.time.LocalDateTime.now()
    val passes = buildList {
      for (i in 0 until arr.length()) {
        val item = arr.optJSONObject(i) ?: continue
        val url = item.optString("url", "")
        if (url.isEmpty()) continue
        val teeDate = item.optString("teeDate", "")
        val teeTime = item.optString("teeTime", "")
        // Filter out expired passes (tee time has already passed)
        if (teeDate.isNotEmpty() && teeTime.isNotEmpty()) {
          try {
            val teeDateTime = java.time.LocalDateTime.parse("${teeDate}T${teeTime}:00")
            if (teeDateTime.isBefore(now)) continue
          } catch (_: Exception) { }
        }
        add(QrPass(
          title = item.optString("title", "Starter pass"),
          url = url,
          teeDate = teeDate,
          teeTime = teeTime
        ))
      }
    }
    qrPasses = passes
    currentQrIndex = 0
    // Keep legacy field in sync
    qr = passes.firstOrNull()
    screen = Screen.QR
  }

  fun onCreateRoundOptions(json: org.json.JSONObject) {
    val arr = json.optJSONArray("players")
    createRoundSuggestedPlayers = if (arr == null) emptyList() else buildList {
      for (i in 0 until arr.length()) {
        val item = arr.optJSONObject(i) ?: continue
        add(
          WatchPlayer(
            golferId = item.optString("golferId"),
            name = item.optString("name", "Player"),
            index = item.optInt("index", 12),
            grade = item.optString("grade", "C")
          )
        )
      }
    }
  }

  fun onCreateRoundError(message: String) {
    createRoundError = message
    creatingRound = false
  }

  fun onTeeCountdown(json: org.json.JSONObject) {
    teeCountdown = TeeCountdown(
      bookingId = json.optString("bookingId"),
      title = json.optString("title", "Tee time"),
      teeDate = json.optString("teeDate"),
      teeTime = json.optString("teeTime"),
      startsInSeconds = json.optInt("startsInSeconds", 0)
    )
    screen = Screen.COUNTDOWN
  }

  /** Apply a score persisted on the phone so the watch stays in realtime. */
  fun onRemoteScore(playerId: String, hole: Int, strokes: Int) {
    val config = config ?: return
    val list = scored.getOrPut(playerId) { MutableList(config.holes.size) { null } }
    if (hole in 1..list.size) list[hole - 1] = strokes
    if (playerId == currentPlayerId) syncCurrentStrokes()
    maybeComplete()
  }

  fun roundIsComplete(): Boolean {
    val config = config ?: return false
    for (player in config.players) {
      val list = scored[player.golferId] ?: return false
      for (i in 0 until config.holes.size) {
        if (list.getOrNull(i) == null) return false
      }
    }
    return true
  }

  /** Fires the celebration the moment the last hole is scored. */
  fun maybeComplete() {
    val config = config ?: return
    if (config.hole < config.holes.size) return
    if (!roundIsComplete()) return
    computeSummary()
    celebrating = true
  }

  fun computeSummary() {
    val config = config ?: return
    var total = 0
    var par = 0
    for (i in 0 until config.holes.size) {
      for (player in config.players) {
        scored[player.golferId]?.getOrNull(i)?.let { total += it }
      }
      config.holes[i].par?.let { par += it }
    }
    summaryStrokes = total
    summaryToPar = total - par
    summaryShowing = true
  }

  fun dismissCelebration() {
    celebrating = false
  }

  fun player(): WatchPlayer? {
    val config = config ?: return null
    return config.players.firstOrNull { it.golferId == currentPlayerId } ?: config.players.firstOrNull()
  }

  fun hole(): WatchHole? {
    val config = config ?: return null
    val idx = config.hole - 1
    return config.holes.getOrNull(idx)
  }

  fun setPlayer(player: WatchPlayer) {
    currentPlayerId = player.golferId
    syncCurrentStrokes()
  }

  fun commit(strokes: Int) {
    val config = config ?: return
    val player = player() ?: return
    val hole = config.hole
    val list = scored.getOrPut(player.golferId) { MutableList(config.holes.size) { null } }
    if (hole in 1..list.size) list[hole - 1] = strokes
    currentStrokes = strokes
    WearDataClient.sendScore(config.roundId, player.golferId, hole, strokes)
    WearDataClient.sendSyncStatus("queued", 1)
    markActivity()
    maybeCelebrate(strokes = strokes, hole = hole)
  }

  /** Fires once per hole the instant a stroke lands under par — the vibration
   *  itself happens in the UI (ScoreEntryView's LaunchedEffect on this
   *  field), since that needs a Context this plain state object doesn't have. */
  private fun maybeCelebrate(strokes: Int, hole: Int) {
    val par = hole()?.par ?: return
    if (strokes >= par || celebratedHole == hole) return
    celebratedHole = hole
    holeCelebration = if (par - strokes >= 2) "EAGLE" else "BIRDIE"
  }

  fun moveToNextHole() {
    val config = config ?: return
    if (config.hole >= config.holes.size) {
      maybeComplete()
    } else {
      config.hole += 1
      syncCurrentStrokes()
      notifyHoleEntered()
    }
  }

  fun moveToPreviousHole() {
    val config = config ?: return
    if (config.hole > 1) {
      config.hole -= 1
      syncCurrentStrokes()
      notifyHoleEntered()
    }
  }

  /** Tells the phone which hole the Wear golfer is on after a manual
   *  Back/Next tap, so the phone's live-scoring view doesn't silently drift
   *  out of sync until the next score is entered (which carries its own
   *  hole number). Mirrors iOS's ScoreEntryView.moveHole(). */
  private fun notifyHoleEntered() {
    val config = config ?: return
    val playerId = currentPlayerId ?: config.players.firstOrNull()?.golferId ?: return
    WearDataClient.sendHoleEntered(config.roundId, playerId, config.hole)
  }

  fun advanceTo(hole: Int) {
    val config = config ?: return
    config.hole = hole.coerceIn(1, config.holes.size)
    lastHoleEntered = null
    syncCurrentStrokes()
  }

  fun onScoreAck(localId: String, ok: Boolean) {
    if (ok) {
      syncStatus = "synced"
      pending = 0
    } else {
      syncStatus = "queued"
    }
  }

  fun onSyncStatus(status: String, pendingCount: Int) {
    syncStatus = status
    pending = pendingCount
  }

  fun onHoleChanged(holeNumber: Int) {
    advanceTo(holeNumber)
  }

  fun onLocationConfig(enabled: Boolean, intervalSeconds: Double) {
    val config = config ?: return
    LocationTracker.configure(
      roundId = config.roundId,
      playerId = currentPlayerId,
      holes = config.holes,
      enabled = enabled,
      intervalSeconds = intervalSeconds
    )
  }

  fun onSummaryAck() {
    config = null
    currentPlayerId = null
    scored.clear()
    lastHoleEntered = null
    currentStrokes = 1
    screen = Screen.MENU
    celebrating = false
    summaryShowing = false
    pendingSyncRound = false
    LocationTracker.stop()
  }

  /** Create a round locally when the phone is unreachable.
   *  Uses standard 18-hole layout with par 72. The round will be synced to the
   *  backend once the phone reconnects (via [WearDataClient]'s pending queue). */
  fun createLocalRound(
    grouping: String,
    scoringFormat: String,
    holeType: String,
    teeColor: String,
    playerNames: List<String> = emptyList()
  ) {
    val holes = buildHoles(holeType)
    val roundId = "local_" + java.util.UUID.randomUUID().toString().take(8)
    val groupLabel = when (grouping) {
      "pair" -> "Pairs"
      "team" -> "Team"
      else -> "Solo"
    }
    val scoringLabel = when (scoringFormat) {
      "stableford" -> "Stableford"
      "match" -> "Match play"
      else -> "Stroke play"
    }
    val dateLabel = java.text.SimpleDateFormat("dd MMM yyyy", java.util.Locale.US)
      .format(java.util.Date())

    // Build player list: "You" always first, then suggested players if any
    val allPlayers = mutableListOf(
      WatchPlayer(
        golferId = "local_self",
        name = "You",
        index = 12,
        grade = "C"
      )
    )
    allPlayers.addAll(playerNames.mapIndexed { i, name ->
      WatchPlayer(
        golferId = "local_p${i + 1}",
        name = name,
        index = 12,
        grade = "C"
      )
    })

    val newConfig = RoundConfig(
      roundId = roundId,
      name = "$groupLabel · $scoringLabel · $dateLabel",
      format = scoringFormat,
      hole = 1,
      holes = holes,
      players = allPlayers,
      startedAt = java.time.Instant.now().toString(),
      locationOptIn = false
    )

    applyConfig(newConfig)
    pendingSyncRound = true
    syncStatus = "offline"
  }

  /** Called when the phone reconnects and the pending local round has been
   *  synced to the backend. Replaces the local round ID with the real one. */
  fun onRoundSynced(realRoundId: String) {
    val cfg = config ?: return
    // Replace the local_ roundId with the real backend ID
    config = cfg.copy(roundId = realRoundId)
    pendingSyncRound = false
    syncStatus = "synced"
    // Persist so the real roundId survives an app restart
    try {
      val prefs = appContext?.getSharedPreferences("tyb_watch", android.content.Context.MODE_PRIVATE)
      prefs?.edit()?.putString("pending_sync_round_id", realRoundId)?.apply()
    } catch (_: Exception) {}
  }

  private fun buildHoles(holeType: String): List<WatchHole> {
    // Standard 18-hole layout: total par 72
    val parPattern = intArrayOf(4, 4, 3, 5, 4, 4, 3, 5, 4, 4, 3, 5, 4, 4, 3, 5, 4, 4)
    val yardPattern = intArrayOf(380, 420, 180, 520, 390, 410, 200, 480, 360,
      400, 190, 500, 370, 430, 170, 490, 385, 415)

    val count = when (holeType) {
      "front_9" -> 9
      "back_9" -> 9
      else -> 18
    }
    val startIdx = if (holeType == "back_9") 9 else 0

    return (0 until count).map { i ->
      val idx = (startIdx + i) % 18
      WatchHole(
        index = i + 1,
        par = parPattern[idx],
        yards = yardPattern[idx],
        lat = null,
        lng = null,
        radiusMeters = null
      )
    }
  }

  private fun markActivity() {
    LocationTracker.markActivity()
  }

  private fun syncCurrentStrokes() {
    val config = config ?: return
    val player = player() ?: return
    currentStrokes = scored[player.golferId]?.getOrNull(config.hole - 1) ?: 1
  }
}
