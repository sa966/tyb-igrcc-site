import Foundation
@preconcurrency import CoreLocation
import HealthKit
import Combine

/// GPS + geofencing for an active round (watch side).
///
/// A `HKWorkoutSession` is the OS-sanctioned way to keep GPS running for
/// hours in the background instead of being suspended after a few minutes.
/// While the workout is active, `CLLocationManager` keeps delivering fixes.
///
/// - Location pings every `locationInterval` seconds (15-30s) while the round
///   is active — never continuous streaming.
/// - Each hole with `lat/lng/radiusMeters` becomes a distance-based entry zone
///   (region callbacks are unavailable on watchOS); entry fires a
///   `hole:entered` style event that auto-advances the scoring screen.
/// - Opt-in per round (never a standing permission).
/// - Stops automatically on round end or after an inactivity timeout (no
///   movement + no score entry for `inactivityTimeout`).
@MainActor
final class LocationService: NSObject, ObservableObject, CLLocationManagerDelegate {
  static let shared = LocationService()

  @Published var isTracking = false
  @Published var lastHoleEntered: Int?
  @Published var lastFix: CLLocation?

  private let locationManager = CLLocationManager()
  private var workoutSession: HKWorkoutSession?
  private var healthStore: HKHealthStore?

  private var roundId: String?
  private var playerId: String?
  private var holes: [WatchHole] = []
  var locationEnabled = false
  var locationInterval: TimeInterval = 20
  private var pingTimer: Timer?
  private var inactivityTimer: Timer?
  private var lastActivity = Date()

  let inactivityTimeout: TimeInterval = 30 * 60 // 30 minutes

  private override init() {
    super.init()
    locationManager.delegate = self
    locationManager.desiredAccuracy = kCLLocationAccuracyHundredMeters
    locationManager.distanceFilter = 10
  }

  // MARK: - Lifecycle

  func configure(roundId: String, playerId: String?, holes: [WatchHole], enabled: Bool, intervalSeconds: Double) {
    self.roundId = roundId
    self.playerId = playerId
    self.holes = holes
    locationEnabled = enabled
    locationInterval = max(10, min(intervalSeconds, 60))

    if enabled && !isTracking {
      requestAndStart()
    } else if !enabled && isTracking {
      stop()
    }
  }

  func markActivity() {
    lastActivity = Date()
    resetInactivityTimer()
  }

  func requestAndStart() {
    switch locationManager.authorizationStatus {
    case .notDetermined:
      locationManager.requestWhenInUseAuthorization()
    case .authorizedWhenInUse, .authorizedAlways:
      startTracking()
    default:
      // Denied / restricted — continue without location, hole auto-advance
      // falls back to manual swipe. Never crash the round.
      break
    }
  }

  func startTracking() {
    guard locationEnabled, !isTracking else { return }
    startWorkoutSession()
    locationManager.startUpdatingLocation()
    isTracking = true
    markActivity()
    startPingTimer()
  }

  func stop() {
    pingTimer?.invalidate()
    pingTimer = nil
    inactivityTimer?.invalidate()
    inactivityTimer = nil
    locationManager.stopUpdatingLocation()
    stopWorkoutSession()
    isTracking = false
    lastHoleEntered = nil
  }

  // MARK: - Workout session (keeps GPS alive in the background)

  private func startWorkoutSession() {
    guard HKHealthStore.isHealthDataAvailable() else { return }
    let store = HKHealthStore()
    healthStore = store
    let configuration = HKWorkoutConfiguration()
    configuration.activityType = .golf
    configuration.locationType = .outdoor
    do {
      let session = try HKWorkoutSession(healthStore: store, configuration: configuration)
      session.startActivity(with: Date())
      workoutSession = session
    } catch {
      // Workout session is best-effort; raw location still streams while the
      // watch app is on-screen.
      workoutSession = nil
    }
  }

  private func stopWorkoutSession() {
    workoutSession?.end()
    workoutSession = nil
  }

  // MARK: - Location pings (15-30s, tied to the workout)

  private func startPingTimer() {
    pingTimer?.invalidate()
    let timer = Timer(timeInterval: locationInterval, repeats: true) { [weak self] _ in
      Task { @MainActor in
        self?.sendPing()
      }
    }
    RunLoop.main.add(timer, forMode: .common)
    pingTimer = timer
  }

  private func sendPing() {
    guard locationEnabled, let roundId, isTracking,
          let fix = lastFix ?? locationManager.location else { return }
    let payload = LocationPayload(
      roundId: roundId,
      playerId: playerId ?? "",
      lat: fix.coordinate.latitude,
      lng: fix.coordinate.longitude,
      accuracy: fix.horizontalAccuracy
    )
    WatchConnectivityManager.shared.sendLocation(payload)
  }

  // MARK: - Hole entry detection (distance-based; geofencing callbacks are
  // unavailable on watchOS)

  private func checkHoleEntry(at location: CLLocation) {
    guard let roundId else { return }
    for hole in holes {
      guard let lat = hole.lat, let lng = hole.lng else { continue }
      let radius = min(max(hole.radiusMeters ?? 60, 25), 500)
      let center = CLLocation(latitude: lat, longitude: lng)
      guard location.distance(from: center) <= radius else { continue }
      guard hole.index != lastHoleEntered else { break }
      lastHoleEntered = hole.index
      WatchConnectivityManager.shared.sendHoleEntered(
        roundId: roundId,
        playerId: playerId ?? "",
        holeNumber: hole.index
      )
      NotificationCenter.default.post(
        name: .tybHoleEntered,
        object: nil,
        userInfo: ["hole": hole.index]
      )
      break
    }
  }

  // MARK: - Inactivity timeout

  private func resetInactivityTimer() {
    inactivityTimer?.invalidate()
    let timer = Timer(timeInterval: inactivityTimeout, repeats: false) { [weak self] _ in
      Task { @MainActor in
        self?.stop()
      }
    }
    RunLoop.main.add(timer, forMode: .common)
    inactivityTimer = timer
  }

  // MARK: - CLLocationManagerDelegate

  func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
    if manager.authorizationStatus == .authorizedWhenInUse
      || manager.authorizationStatus == .authorizedAlways {
      startTracking()
    }
  }

  func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
    guard let location = locations.last else { return }
    lastFix = location
    markActivity()
    checkHoleEntry(at: location)
  }

  func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
    // GPS failure is non-fatal: scoring keeps working, auto-advance pauses.
  }
}

extension Notification.Name {
  static let tybHoleEntered = Notification.Name("tyb.holeEntered")
}
