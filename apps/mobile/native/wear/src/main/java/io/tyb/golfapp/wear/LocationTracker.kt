package io.tyb.golfapp.wear

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Looper
import java.util.Timer
import java.util.TimerTask
import kotlin.concurrent.schedule

/**
 * Foreground GPS + distance-based hole auto-advance for an active round —
 * the Wear OS counterpart of apps/mobile/native/watch/LocationService.swift.
 *
 * One deliberate gap vs iOS: the watchOS version uses an HKWorkoutSession to
 * keep GPS alive when the watch face is off; Wear OS has no equivalent
 * without a full foreground Service (persistent notification, its own
 * lifecycle, more surface area to get wrong with no way to compile-verify
 * it here). This tracks only while MainActivity is visible — same lifecycle
 * as the rest of the Wear scoring UI — which still covers the common case
 * of glancing at the watch walking to the next tee.
 *
 * - Pings the phone with a location fix every `intervalSeconds` (10-60s)
 *   while a round is active — never continuous streaming.
 * - Each hole with lat/lng/radiusMeters is a distance-based entry zone;
 *   crossing into it sends the same `hole_entered` event manual Prev/Next
 *   sends, so it plugs into the existing sync path with no special-casing.
 * - Opt-in per round (`RoundConfig.locationOptIn`), never a standing
 *   permission grab — if it's denied, tracking just no-ops and scoring
 *   keeps working with manual hole navigation.
 * - Stops on round end or after 30 minutes with no GPS fix / no activity.
 */
object LocationTracker : LocationListener {
  private var appContext: Context? = null
  private var locationManager: LocationManager? = null
  private var roundId: String? = null
  private var playerId: String? = null
  private var holes: List<WatchHole> = emptyList()
  private var intervalMs: Long = 20_000
  private var lastHoleEntered: Int? = null
  private var lastFix: Location? = null
  private var pingTimer: Timer? = null
  private var inactivityTimer: Timer? = null

  var isTracking = false
    private set

  private const val MIN_INTERVAL_MS = 10_000L
  private const val MAX_INTERVAL_MS = 60_000L
  private const val INACTIVITY_TIMEOUT_MS = 30 * 60 * 1000L

  fun init(context: Context) {
    if (appContext == null) appContext = context.applicationContext
  }

  /** Called from WatchState whenever the round config or location-opt-in
   *  changes — starts/stops tracking to match, same shape as iOS's
   *  LocationService.configure(). */
  fun configure(roundId: String, playerId: String?, holes: List<WatchHole>, enabled: Boolean, intervalSeconds: Double) {
    this.roundId = roundId
    this.playerId = playerId
    this.holes = holes
    intervalMs = (intervalSeconds * 1000).toLong().coerceIn(MIN_INTERVAL_MS, MAX_INTERVAL_MS)

    if (enabled && !isTracking) {
      start()
    } else if (!enabled && isTracking) {
      stop()
    }
  }

  fun start() {
    if (isTracking) return
    val context = appContext ?: return
    val hasPermission = context.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
    if (!hasPermission) return // Denied/not yet granted — manual hole nav still works, never blocks scoring.

    val manager = context.getSystemService(Context.LOCATION_SERVICE) as? LocationManager ?: return
    try {
      manager.requestLocationUpdates(LocationManager.GPS_PROVIDER, 5_000L, 10f, this, Looper.getMainLooper())
      locationManager = manager
      isTracking = true
      markActivity()
    } catch (e: SecurityException) {
      isTracking = false
    } catch (e: IllegalArgumentException) {
      // GPS provider unavailable on this device/emulator — no-op, same
      // fallback as a denied permission.
      isTracking = false
    }
  }

  fun stop() {
    pingTimer?.cancel()
    pingTimer = null
    inactivityTimer?.cancel()
    inactivityTimer = null
    locationManager?.removeUpdates(this)
    locationManager = null
    isTracking = false
    lastHoleEntered = null
  }

  fun markActivity() {
    resetInactivityTimer()
  }

  private fun resetInactivityTimer() {
    inactivityTimer?.cancel()
    inactivityTimer = Timer().apply {
      schedule(INACTIVITY_TIMEOUT_MS) { stop() }
    }
  }

  private fun startPingTimerIfNeeded() {
    if (pingTimer != null) return
    pingTimer = Timer().apply {
      scheduleAtFixedRate(object : TimerTask() {
        override fun run() {
          sendPing()
        }
      }, intervalMs, intervalMs)
    }
  }

  private fun sendPing() {
    val rid = roundId ?: return
    val fix = lastFix ?: return
    WearDataClient.sendLocation(rid, playerId ?: "", fix.latitude, fix.longitude, fix.accuracy.toDouble())
  }

  private fun checkHoleEntry(location: Location) {
    val rid = roundId ?: return
    for (hole in holes) {
      val lat = hole.lat ?: continue
      val lng = hole.lng ?: continue
      val radius = (hole.radiusMeters ?: 60.0).coerceIn(25.0, 500.0)
      val center = Location("tyb").apply {
        latitude = lat
        longitude = lng
      }
      if (location.distanceTo(center) > radius) continue
      if (hole.index == lastHoleEntered) break
      lastHoleEntered = hole.index
      WearDataClient.sendHoleEntered(rid, playerId ?: "", hole.index)
      break
    }
  }

  override fun onLocationChanged(location: Location) {
    lastFix = location
    markActivity()
    startPingTimerIfNeeded()
    checkHoleEntry(location)
  }
}
