package io.tyb.golfapp.wear

import android.Manifest
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Color
import android.os.Bundle
import android.os.VibrationEffect
import android.os.Vibrator
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.foundation.Canvas
import androidx.compose.ui.graphics.asImageBitmap
// Aliased: android.graphics.Color is already imported above (for the QR
// bitmap) and MainActivity.kt:275 references a bare `Color.White` with
// neither import qualified — pre-existing, not touched here. Aliasing
// Compose's Color avoids adding a second conflicting bare import.
import androidx.compose.ui.graphics.Color as ComposeColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.wear.compose.material.Button
import androidx.wear.compose.material.ButtonDefaults
import androidx.wear.compose.material.MaterialTheme
import androidx.wear.compose.material.Scaffold
import androidx.wear.compose.material.Text
import androidx.wear.compose.material.TimeText
import com.google.zxing.BarcodeFormat
import com.google.zxing.common.BitMatrix
import com.google.zxing.qrcode.QRCodeWriter
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import androidx.compose.runtime.rememberCoroutineScope

/**
 * TYB Wear OS companion app: hole-by-hole scoring relayed through the phone,
 * plus the companion menu (start a round, game history, starter QR pass, and
 * the next tee-off countdown).
 */
class MainActivity : ComponentActivity() {
  private val requestLocationPermission =
    registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
      // Opt-in only: a denial just means hole auto-advance stays manual —
      // scoring itself never depends on this.
      if (granted) LocationTracker.start()
    }

  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    WearDataClient.init(applicationContext)
    WatchState.init(applicationContext)
    LocationTracker.init(applicationContext)
    WearDataClient.sendJoinRound()
    requestLocationPermission.launch(Manifest.permission.ACCESS_FINE_LOCATION)

    setContent {
      MaterialTheme {
        Scaffold(timeText = { TimeText() }) {
          WatchRoot()
        }
      }
    }
  }
}

// ---------------------------------------------------------------------
// Root routing
// ---------------------------------------------------------------------

@Composable
private fun WatchRoot() {
  when {
    WatchState.celebrating -> CelebrationView()
    WatchState.summaryShowing -> SummaryView()
    WatchState.config == null && WatchState.screen == WatchState.Screen.SCORING ->
      // No round pushed yet; fall back to the menu.
      MenuView()
    else ->
      when (WatchState.screen) {
        WatchState.Screen.SCORING -> ScoreEntryView()
        WatchState.Screen.HISTORY -> HistoryView()
        WatchState.Screen.QR -> QrView()
        WatchState.Screen.COUNTDOWN -> CountdownView()
        WatchState.Screen.CREATE_ROUND -> CreateRoundView()
        WatchState.Screen.MENU -> MenuView()
      }
  }
}

// ---------------------------------------------------------------------
// Menu
// ---------------------------------------------------------------------

@Composable
private fun MenuView() {
  Column(
    modifier = Modifier
      .fillMaxSize()
      .verticalScroll(rememberScrollState())
      .padding(horizontal = 12.dp, vertical = 8.dp),
    horizontalAlignment = Alignment.CenterHorizontally
  ) {
    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.SpaceBetween,
      verticalAlignment = Alignment.CenterVertically
    ) {
      Text("TYB GOLF", fontSize = 13.sp, fontWeight = FontWeight.Bold)
      Text(
        text = when (WatchState.syncStatus) {
          "synced" -> "Live"
          "offline" -> "Offline"
          else -> "${WatchState.pending} queued"
        },
        fontSize = 10.sp,
        color = when (WatchState.syncStatus) {
          "offline" -> MaterialTheme.colors.error
          else -> MaterialTheme.colors.primary
        }
      )
    }

    if (WatchState.config != null) {
      MenuRow(label = "Resume round", detail = WatchState.config?.name.orEmpty()) {
        WatchState.show(WatchState.Screen.SCORING)
      }
    }

    if (WatchState.pendingSyncRound) {
      Row(
        modifier = Modifier.fillMaxWidth().padding(vertical = 2.dp),
        horizontalArrangement = Arrangement.Center,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Text(
          "⏳ Will sync when phone connects",
          fontSize = 9.sp,
          color = MaterialTheme.colors.onSurface.copy(alpha = 0.5f),
          textAlign = TextAlign.Center
        )
      }
    }

    if (WatchState.teeCountdown != null) {
      MenuRow(label = "Tee time", detail = "Next tee-off countdown") {
        WatchState.show(WatchState.Screen.COUNTDOWN)
      }
    }

    MenuRow(label = "Start a round", detail = "Set it up right here") {
      WatchState.createRoundError = null
      WatchState.show(WatchState.Screen.CREATE_ROUND)
      WearDataClient.sendCreateRoundOptionsRequest()
    }

    MenuRow(label = "Game history", detail = "Past rounds") {
      WearDataClient.sendHistoryRequest()
    }

    MenuRow(label = "Starter pass", detail = "Show to the starter") {
      WearDataClient.sendQrRequest()
    }
  }
}

@Composable
private fun MenuRow(label: String, detail: String, onClick: () -> Unit) {
  Button(
    onClick = onClick,
    modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp),
    shape = RoundedCornerShape(14.dp)
  ) {
    Column(
      modifier = Modifier.fillMaxWidth().padding(vertical = 2.dp),
      horizontalAlignment = Alignment.CenterHorizontally
    ) {
      Text(label, fontSize = 12.sp, fontWeight = FontWeight.Bold)
      if (detail.isNotEmpty()) {
        Text(detail, fontSize = 9.sp, color = MaterialTheme.colors.onSurface.copy(alpha = 0.6f))
      }
    }
  }
}

// ---------------------------------------------------------------------
// Game history
// ---------------------------------------------------------------------

@Composable
private fun HistoryView() {
  Column(
    modifier = Modifier.fillMaxSize().padding(horizontal = 12.dp, vertical = 8.dp),
    horizontalAlignment = Alignment.CenterHorizontally
  ) {
    HistoryHeader("Game history")

    if (WatchState.history.isEmpty()) {
      Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Text("No rounds yet", fontSize = 12.sp, textAlign = TextAlign.Center)
      }
    } else {
      Column(
        modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(4.dp)
      ) {
        WatchState.history.forEach { round ->
          Button(
            onClick = { WearDataClient.sendOpenRound(round.roundId) },
            modifier = Modifier.fillMaxWidth()
          ) {
            Row(
              modifier = Modifier.fillMaxWidth(),
              horizontalArrangement = Arrangement.SpaceBetween,
              verticalAlignment = Alignment.CenterVertically
            ) {
              Column(horizontalAlignment = Alignment.Start) {
                Text(round.name, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                Text(round.date, fontSize = 9.sp, color = MaterialTheme.colors.onSurface.copy(alpha = 0.6f))
              }
              Text(
                text = if (round.isComplete) "Done" else "In play",
                fontSize = 11.sp,
                fontWeight = FontWeight.Bold,
                color = if (round.isComplete) MaterialTheme.colors.primary else MaterialTheme.colors.error
              )
            }
          }
        }
      }
    }
  }
}

@Composable
private fun HistoryHeader(title: String) {
  Row(
    modifier = Modifier.fillMaxWidth().padding(bottom = 4.dp),
    horizontalArrangement = Arrangement.SpaceBetween,
    verticalAlignment = Alignment.CenterVertically
  ) {
    Button(onClick = { WatchState.show(WatchState.Screen.MENU) }, modifier = Modifier.width(64.dp)) {
      Text("←", fontSize = 14.sp)
    }
    Text(title, fontSize = 12.sp, fontWeight = FontWeight.Bold)
    Spacer(Modifier.width(64.dp))
  }
}

// ---------------------------------------------------------------------
// Starter QR pass
// ---------------------------------------------------------------------

@Composable
private fun QrView() {
  val passes = WatchState.qrPasses
  val singleQr = WatchState.qr
  // Backward compat: if legacy `qr` is set but `qrPasses` is empty, use it
  val effectivePasses = if (passes.isNotEmpty()) passes else listOfNotNull(singleQr)
  var pagerState = androidx.compose.foundation.pager.rememberPagerState(
    initialPage = WatchState.currentQrIndex.coerceIn(0, (effectivePasses.size - 1).coerceAtLeast(0)),
    pageCount = { effectivePasses.size }
  )

  // Keep WatchState in sync with pager
  LaunchedEffect(pagerState.currentPage) {
    WatchState.currentQrIndex = pagerState.currentPage
  }

  Column(
    modifier = Modifier.fillMaxSize().padding(horizontal = 12.dp, vertical = 8.dp),
    horizontalAlignment = Alignment.CenterHorizontally,
    verticalArrangement = Arrangement.Center
  ) {
    HistoryHeader("Starter pass")

    if (effectivePasses.isEmpty()) {
      Text("No active booking", fontSize = 12.sp, textAlign = TextAlign.Center)
    } else if (effectivePasses.size == 1) {
      // Single pass — no pager needed
      val pass = effectivePasses[0]
      val bitmap = remember(pass.url) { qrBitmap(pass.url) }
      if (bitmap != null) {
        androidx.compose.foundation.Image(
          bitmap = bitmap.asImageBitmap(),
          contentDescription = "Starter QR",
          modifier = Modifier
            .size(110.dp)
            .background(androidx.compose.ui.graphics.Color.White, RoundedCornerShape(10.dp))
            .padding(4.dp)
        )
      }
      Spacer(Modifier.height(6.dp))
      Text(pass.title, fontSize = 11.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center)
      if (pass.teeDate.isNotEmpty() || pass.teeTime.isNotEmpty()) {
        Text("${pass.teeDate} · ${pass.teeTime}", fontSize = 9.sp, color = MaterialTheme.colors.onSurface.copy(alpha = 0.6f))
      }
      Text("Show to the starter", fontSize = 9.sp, color = MaterialTheme.colors.onSurface.copy(alpha = 0.6f))
    } else {
      // Multiple passes — swipable pager
      androidx.compose.foundation.pager.HorizontalPager(
        state = pagerState,
        modifier = Modifier.fillMaxWidth()
      ) { page ->
        val pass = effectivePasses[page]
        val bitmap = remember(pass.url) { qrBitmap(pass.url) }
        Column(
          modifier = Modifier.fillMaxWidth(),
          horizontalAlignment = Alignment.CenterHorizontally
        ) {
          if (bitmap != null) {
            androidx.compose.foundation.Image(
              bitmap = bitmap.asImageBitmap(),
              contentDescription = "Starter QR ${page + 1}",
              modifier = Modifier
                .size(110.dp)
                .background(androidx.compose.ui.graphics.Color.White, RoundedCornerShape(10.dp))
                .padding(4.dp)
            )
          }
          Spacer(Modifier.height(6.dp))
          Text(pass.title, fontSize = 11.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center)
          if (pass.teeDate.isNotEmpty() || pass.teeTime.isNotEmpty()) {
            Text("${pass.teeDate} · ${pass.teeTime}", fontSize = 9.sp, color = MaterialTheme.colors.onSurface.copy(alpha = 0.6f))
          }
        }
      }
      // Page indicators
      Spacer(Modifier.height(6.dp))
      Row(
        horizontalArrangement = Arrangement.spacedBy(4.dp, Alignment.CenterHorizontally)
      ) {
        repeat(effectivePasses.size) { index ->
          Box(
            modifier = Modifier
              .size(6.dp)
              .background(
                if (index == pagerState.currentPage) MaterialTheme.colors.primary
                else MaterialTheme.colors.onSurface.copy(alpha = 0.3f),
                RoundedCornerShape(3.dp)
              )
          )
        }
      }
      Text("Swipe for more · Show to the starter", fontSize = 8.sp, color = MaterialTheme.colors.onSurface.copy(alpha = 0.5f))
    }
  }
}

private fun qrBitmap(text: String): Bitmap? {
  return try {
    val matrix: BitMatrix = QRCodeWriter().encode(text, BarcodeFormat.QR_CODE, 220, 220)
    val width = matrix.width
    val height = matrix.height
    val pixels = IntArray(width * height)
    for (y in 0 until height) {
      for (x in 0 until width) {
        pixels[y * width + x] = if (matrix.get(x, y)) Color.BLACK else Color.WHITE
      }
    }
    Bitmap.createBitmap(width, height, Bitmap.Config.RGB_565).apply {
      setPixels(pixels, 0, width, 0, 0, width, height)
    }
  } catch (e: Exception) {
    null
  }
}

// ---------------------------------------------------------------------
// Create a round (on-watch)
// ---------------------------------------------------------------------

/**
 * Lets a golfer set up and start a round entirely from the watch — grouping,
 * scoring format, hole type, tee colour and suggested playing partners —
 * mirroring the phone's own play-setup labels/defaults so a round started
 * here reads identically once it lands in the app. Ported from the iOS
 * CreateRoundView (apps/mobile/native/watch/MenuViews.swift).
 */
@Composable
private fun CreateRoundView() {
  var grouping by remember { mutableStateOf("individual") }
  var scoringFormat by remember { mutableStateOf("stroke") }
  var holeType by remember { mutableStateOf("full_18") }
  var teeColor by remember { mutableStateOf("White") }
  val selectedPlayerIds = remember { mutableStateListOf<String>() }
  val teeColors = listOf("White", "Yellow", "Blue", "Red")
  val scope = rememberCoroutineScope()

  Column(
    modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 12.dp, vertical = 8.dp),
    horizontalAlignment = Alignment.CenterHorizontally
  ) {
    HistoryHeader("New round")

    CycleRow(label = "Format", value = groupingLabel(grouping)) {
      grouping = nextOf(grouping, listOf("individual", "pair", "team"))
    }
    CycleRow(label = "Scoring", value = scoringLabel(scoringFormat)) {
      scoringFormat = nextOf(scoringFormat, listOf("stroke", "stableford", "match"))
    }
    CycleRow(label = "Holes", value = holeTypeLabel(holeType)) {
      holeType = nextOf(holeType, listOf("full_18", "front_9", "back_9"))
    }
    CycleRow(label = "Tee", value = teeColor) {
      teeColor = nextOf(teeColor, teeColors)
    }

    Text(
      text = "Suggested players",
      fontSize = 9.sp,
      fontWeight = FontWeight.Bold,
      color = MaterialTheme.colors.onSurface.copy(alpha = 0.6f),
      modifier = Modifier.fillMaxWidth().padding(top = 6.dp, bottom = 2.dp)
    )
    if (WatchState.createRoundSuggestedPlayers.isEmpty()) {
      Text("Playing alone", fontSize = 10.sp, color = MaterialTheme.colors.onSurface.copy(alpha = 0.6f))
    } else {
      WatchState.createRoundSuggestedPlayers.forEach { p ->
        val active = selectedPlayerIds.contains(p.golferId)
        Button(
          onClick = {
            if (active) selectedPlayerIds.remove(p.golferId) else selectedPlayerIds.add(p.golferId)
          },
          modifier = Modifier.fillMaxWidth().padding(vertical = 2.dp),
          colors = ButtonDefaults.buttonColors(
            backgroundColor = if (active) MaterialTheme.colors.primary else MaterialTheme.colors.surface
          )
        ) {
          Text(p.name, fontSize = 10.sp, fontWeight = FontWeight.Bold)
        }
      }
    }

    WatchState.createRoundError?.let {
      Text(it, fontSize = 9.sp, color = MaterialTheme.colors.error, textAlign = TextAlign.Center, modifier = Modifier.padding(top = 4.dp))
    }

    Button(
      onClick = {
        WatchState.createRoundError = null
        WatchState.creatingRound = true
        // Try phone first — if unreachable, create a local round and queue sync
        scope.launch {
          val reachable = WearDataClient.isPhoneReachable()
          if (reachable) {
            WearDataClient.sendCreateRoundRequest(
              grouping = grouping,
              scoringFormat = scoringFormat,
              holeType = holeType,
              startingHole = 1,
              teeColor = teeColor,
              playerIds = selectedPlayerIds.toList()
            )
            // Timeout: if phone doesn't respond in 15s, fall back to local
            kotlinx.coroutines.delay(15_000)
            if (WatchState.creatingRound) {
              // Phone didn't respond — create locally
              createLocalRound(
                grouping, scoringFormat, holeType, teeColor,
                selectedPlayerIds.mapNotNull { id ->
                  WatchState.createRoundSuggestedPlayers
                    .firstOrNull { it.golferId == id }?.name
                }
              )
            }
          } else {
            // Phone unreachable — create round locally
            createLocalRound(
              grouping, scoringFormat, holeType, teeColor,
              selectedPlayerIds.mapNotNull { id ->
                WatchState.createRoundSuggestedPlayers
                  .firstOrNull { it.golferId == id }?.name
              }
            )
          }
        }
      },
      enabled = !WatchState.creatingRound,
      modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
      colors = ButtonDefaults.buttonColors(backgroundColor = MaterialTheme.colors.primary)
    ) {
      Text(if (WatchState.creatingRound) "Starting…" else "Start round", fontSize = 12.sp, fontWeight = FontWeight.Bold)
    }
  }
}

@Composable
private fun CycleRow(label: String, value: String, onCycle: () -> Unit) {
  Button(
    onClick = onCycle,
    modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp)
  ) {
    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.SpaceBetween,
      verticalAlignment = Alignment.CenterVertically
    ) {
      Text(label, fontSize = 10.sp, color = MaterialTheme.colors.onSurface.copy(alpha = 0.6f))
      Text(value, fontSize = 11.sp, fontWeight = FontWeight.Bold)
    }
  }
}

private fun nextOf(current: String, options: List<String>): String {
  val idx = options.indexOf(current)
  val nextIdx = (if (idx < 0) 0 else idx + 1) % options.size
  return options[nextIdx]
}

/** Create a local round on the watch (offline-first). Queues the creation
 *  request so the phone can sync it to the backend once it reconnects. */
private fun createLocalRound(
  grouping: String,
  scoringFormat: String,
  holeType: String,
  teeColor: String,
  playerNames: List<String>
) {
  WearDataClient.queueRoundForSync(
    grouping = grouping,
    scoringFormat = scoringFormat,
    holeType = holeType,
    startingHole = 1,
    teeColor = teeColor,
    playerIds = emptyList(),
    playerNames = playerNames
  )
  WatchState.createLocalRound(
    grouping = grouping,
    scoringFormat = scoringFormat,
    holeType = holeType,
    teeColor = teeColor,
    playerNames = playerNames
  )
}

private fun groupingLabel(id: String): String = when (id) {
  "pair" -> "Pairs"
  "team" -> "Team"
  else -> "Solo"
}

private fun scoringLabel(id: String): String = when (id) {
  "stableford" -> "Stableford"
  "match" -> "Match play"
  else -> "Stroke play"
}

private fun holeTypeLabel(id: String): String = when (id) {
  "front_9" -> "Front 9"
  "back_9" -> "Back 9"
  else -> "Full 18"
}

// ---------------------------------------------------------------------
// Tee-off countdown
// ---------------------------------------------------------------------

@Composable
private fun CountdownView() {
  val countdown = WatchState.teeCountdown
  var remaining by remember { mutableLongStateOf((countdown?.startsInSeconds ?: 0).toLong()) }

  LaunchedEffect(countdown?.bookingId) {
    remaining = (countdown?.startsInSeconds ?: 0).toLong()
    while (remaining > 0) {
      delay(1000)
      remaining -= 1
    }
  }

  Column(
    modifier = Modifier.fillMaxSize().padding(horizontal = 12.dp, vertical = 8.dp),
    horizontalAlignment = Alignment.CenterHorizontally,
    verticalArrangement = Arrangement.Center
  ) {
    HistoryHeader("Tee time")
    Spacer(Modifier.height(4.dp))
    Text(countdown?.title ?: "Tee time", fontSize = 10.sp, textAlign = TextAlign.Center)
    Text(formatCountdown(remaining), fontSize = 34.sp, fontWeight = FontWeight.Bold)
    Text(
      text = listOfNotNull(countdown?.teeDate, countdown?.teeTime).joinToString(" · "),
      fontSize = 9.sp,
      color = MaterialTheme.colors.onSurface.copy(alpha = 0.6f)
    )
  }
}

private fun formatCountdown(totalSeconds: Long): String {
  val seconds = if (totalSeconds < 0) 0 else totalSeconds
  val hours = seconds / 3600
  val minutes = (seconds % 3600) / 60
  val secs = seconds % 60
  return if (hours > 0) {
    "%02d:%02d:%02d".format(hours, minutes, secs)
  } else {
    "%02d:%02d".format(minutes, secs)
  }
}

// ---------------------------------------------------------------------
// Celebration + summary
// ---------------------------------------------------------------------

@Composable
private fun CelebrationView() {
  Column(
    modifier = Modifier.fillMaxSize().padding(16.dp),
    horizontalAlignment = Alignment.CenterHorizontally,
    verticalArrangement = Arrangement.Center
  ) {
    Text("🏆", fontSize = 40.sp)
    Text("ROUND COMPLETE", fontSize = 12.sp, fontWeight = FontWeight.Bold)
    Text(
      text = "${WatchState.summaryStrokes} strokes · ${parText(WatchState.summaryToPar)}",
      fontSize = 15.sp,
      fontWeight = FontWeight.Bold
    )
    Spacer(Modifier.height(8.dp))
    Button(onClick = { WatchState.dismissCelebration() }) {
      Text("View summary", fontSize = 12.sp)
    }
  }
}

@Composable
private fun SummaryView() {
  Column(
    modifier = Modifier.fillMaxSize().padding(16.dp),
    horizontalAlignment = Alignment.CenterHorizontally,
    verticalArrangement = Arrangement.Center
  ) {
    Text("${WatchState.summaryStrokes}", fontSize = 44.sp, fontWeight = FontWeight.Bold)
    Text("TOTAL STROKES", fontSize = 9.sp, letterSpacing = 1.sp)
    Text(
      text = parText(WatchState.summaryToPar),
      fontSize = 18.sp,
      fontWeight = FontWeight.Bold,
      color = if (WatchState.summaryToPar > 0) MaterialTheme.colors.error else MaterialTheme.colors.primary
    )
    Spacer(Modifier.height(8.dp))
    Button(
      onClick = {
        val config = WatchState.config
        val summary = org.json.JSONObject()
          .put("roundId", config?.roundId ?: "")
          .put("totalStrokes", WatchState.summaryStrokes)
          .put("toPar", WatchState.summaryToPar)
          .put("holes", config?.holes?.size ?: 18)
          .put("endedAt", java.time.Instant.now().toString())
        WearDataClient.sendRoundSummary(summary)
        WatchState.onSummaryAck()
      }
    ) {
      Text("Finish round", fontSize = 12.sp)
    }
  }
}

private fun parText(toPar: Int): String = when {
  toPar == 0 -> "E"
  toPar > 0 -> "+$toPar"
  else -> toPar.toString()
}

// ---------------------------------------------------------------------
// Scoring
// ---------------------------------------------------------------------

@Composable
private fun ScoreEntryView() {
  val hole = WatchState.hole()
  val player = WatchState.player()
  val currentStrokes = WatchState.currentStrokes
  val status = WatchState.syncStatus
  val context = LocalContext.current

  LaunchedEffect(WatchState.holeCelebration) {
    val label = WatchState.holeCelebration ?: return@LaunchedEffect
    val vibrator = context.getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
    val pattern = if (label == "EAGLE") longArrayOf(0, 60, 60, 60) else longArrayOf(0, 80)
    vibrator?.vibrate(VibrationEffect.createWaveform(pattern, -1))
    delay(1400)
    WatchState.holeCelebration = null
  }

  Column(
    modifier = Modifier.fillMaxSize().padding(horizontal = 12.dp, vertical = 8.dp),
    horizontalAlignment = Alignment.CenterHorizontally
  ) {
    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.SpaceBetween,
      verticalAlignment = Alignment.CenterVertically
    ) {
      Button(
        onClick = { WatchState.exitToMenu() },
        modifier = Modifier.width(40.dp).height(28.dp)
      ) {
        Text("⌂", fontSize = 12.sp)
      }
      Text(
        text = hole?.let { "Hole ${it.index}" } ?: "",
        fontSize = 14.sp,
        fontWeight = FontWeight.Bold
      )
      // Par pill, echoing iOS's gold-on-glass capsule instead of plain text.
      Box(
        modifier = Modifier
          .background(MaterialTheme.colors.primary.copy(alpha = 0.18f), RoundedCornerShape(50))
          .padding(horizontal = 8.dp, vertical = 3.dp)
      ) {
        Text(
          text = "PAR ${hole?.par ?: "-"}",
          fontSize = 9.sp,
          fontWeight = FontWeight.Bold,
          color = MaterialTheme.colors.primary
        )
      }
    }

    Spacer(Modifier.height(4.dp))
    Text(text = player?.name ?: "", fontSize = 11.sp, color = MaterialTheme.colors.onSurface.copy(alpha = 0.8f))
    WatchState.holeCelebration?.let { label ->
      Text(
        text = label,
        fontSize = 9.sp,
        fontWeight = FontWeight.Bold,
        color = MaterialTheme.colors.primary
      )
    }
    Spacer(Modifier.height(2.dp))

    // Stroke count inside a 0-12 progress ring (mirrors iOS's Digital-Crown
    // ring in ScoreEntryView.swift) instead of a bare number — the crown
    // scrub range is otherwise invisible on Wear OS.
    Box(modifier = Modifier.size(86.dp), contentAlignment = Alignment.Center) {
      Canvas(modifier = Modifier.size(86.dp)) {
        val strokeWidthPx = 5.dp.toPx()
        drawArc(
          color = ComposeColor.White.copy(alpha = 0.15f),
          startAngle = -90f,
          sweepAngle = 360f,
          useCenter = false,
          style = Stroke(width = strokeWidthPx, cap = StrokeCap.Round)
        )
        val progress = (currentStrokes.toFloat() / 12f).coerceIn(0f, 1f)
        drawArc(
          color = ComposeColor(0xFFC9962B),
          startAngle = -90f,
          sweepAngle = 360f * progress,
          useCenter = false,
          style = Stroke(width = strokeWidthPx, cap = StrokeCap.Round)
        )
      }
      Text(text = "$currentStrokes", fontSize = 40.sp, fontWeight = FontWeight.Bold)
    }

    Row(
      modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
      horizontalArrangement = Arrangement.SpaceEvenly,
      verticalAlignment = Alignment.CenterVertically
    ) {
      Button(
        onClick = {
          if (currentStrokes > 1) WatchState.commit(currentStrokes - 1)
        },
        modifier = Modifier.width(72.dp)
      ) {
        Text("−", fontSize = 22.sp)
      }
      Button(
        onClick = {
          if (currentStrokes < 12) WatchState.commit(currentStrokes + 1)
        },
        modifier = Modifier.width(72.dp),
        colors = ButtonDefaults.buttonColors(backgroundColor = MaterialTheme.colors.primary)
      ) {
        Text("+", fontSize = 22.sp)
      }
    }

    PlayerChipRow()

    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.SpaceBetween,
      verticalAlignment = Alignment.CenterVertically
    ) {
      Button(onClick = { WatchState.moveToPreviousHole() }) {
        Text("‹ Prev", fontSize = 11.sp)
      }
      Button(
        onClick = { WatchState.moveToNextHole() },
        colors = ButtonDefaults.buttonColors(backgroundColor = MaterialTheme.colors.primary)
      ) {
        Text("Next ›", fontSize = 11.sp)
      }
    }
  }
}

/**
 * Lets a golfer switch which player they're entering strokes for. Ported from
 * the iOS playerStrip — without this, [WatchState.setPlayer] is unreachable
 * from the UI and a multi-golfer round can only ever score whoever loaded
 * first.
 */
@Composable
private fun PlayerChipRow() {
  val players = WatchState.config?.players ?: emptyList()
  if (players.size <= 1) return
  Row(
    modifier = Modifier.fillMaxWidth().padding(vertical = 2.dp),
    horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.CenterHorizontally),
    verticalAlignment = Alignment.CenterVertically
  ) {
    players.forEach { p ->
      val active = p.golferId == WatchState.currentPlayerId
      Button(
        onClick = { WatchState.setPlayer(p) },
        modifier = Modifier.size(30.dp),
        colors = ButtonDefaults.buttonColors(
          backgroundColor = if (active) MaterialTheme.colors.primary else MaterialTheme.colors.surface
        )
      ) {
        Text(initials(p.name), fontSize = 10.sp, fontWeight = FontWeight.Bold)
      }
    }
  }
}

private fun initials(name: String): String {
  val parts = name.trim().split(" ").filter { it.isNotEmpty() }
  val first = parts.firstOrNull()?.take(1) ?: ""
  val last = if (parts.size > 1) parts.last().take(1) else ""
  return (first + last).uppercase()
}
