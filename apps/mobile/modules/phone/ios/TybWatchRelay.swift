internal import ExpoModulesCore
import OSLog
import WatchConnectivity

/**
 * Phone-relay bridge for the TYB watchOS companion app.
 *
 * The watch never talks to the backend directly. WatchConnectivity messages
 * from the watch land here and are re-emitted as JS events; the JS relay
 * (`src/lib/watch-relay.ts`) does the real network/auth work using the same
 * API client and WebSocket channel as the phone screens.
 *
 * Reliable score delivery uses `transferUserInfo` (queued, delivered in the
 * background). Location uses `updateApplicationContext` (latest-wins, never
 * grows the queue). Interactive requests use `sendMessage` when reachable.
 *
 * `WCSessionDelegate` is an NSObject protocol but the Expo `Module` base class
 * is not, so the session delegate lives on a dedicated NSObject that forwards
 * callbacks back into this module.
 */
final class TybWatchRelay: Module {
  static let log = Logger(subsystem: "com.tyb.watchrelay", category: "session")

  private lazy var sessionDelegate = TybWatchSessionDelegate(relay: self)

  private var session: WCSession? {
    WCSession.isSupported() ? WCSession.default : nil
  }

  private let sessionQueue = DispatchQueue(label: "tyb.watchrelay.session")

  func definition() -> ModuleDefinition {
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

    Function("activate") {
      self.setupSession()
    }

    Function("sendRoundConfig") { (config: [String: Any]) in
      self.updateApplicationContext(path: "/round_config", payload: config)
    }

    Function("sendScoreAck") { (payload: [String: Any]) in
      self.sendMessage(path: "/score_ack", payload: payload)
    }

    Function("sendScore") { (payload: [String: Any]) in
      self.sendMessage(path: "/score", payload: payload)
    }

    Function("sendSyncStatus") { (payload: [String: Any]) in
      self.sendMessage(path: "/sync_status", payload: payload)
    }

    Function("sendHole") { (payload: [String: Any]) in
      self.updateApplicationContext(path: "/hole", payload: payload)
    }

    Function("sendSummary") { (payload: [String: Any]) in
      self.transferUserInfo(path: "/summary", payload: payload)
    }

    Function("sendLocationConfig") { (payload: [String: Any]) in
      self.updateApplicationContext(path: "/location_config", payload: payload)
    }

    Function("sendHistory") { (payload: [String: Any]) in
      self.sendMessage(path: "/history", payload: payload)
    }

    Function("sendQr") { (payload: [String: Any]) in
      self.sendMessage(path: "/qr", payload: payload)
    }

    Function("sendQrPasses") { (payload: [String: Any]) in
      self.sendMessage(path: "/qr_passes", payload: payload)
    }

    Function("sendTeeCountdown") { (payload: [String: Any]) in
      self.sendMessage(path: "/tee_countdown", payload: payload)
    }

    Function("sendCreateRoundOptions") { (payload: [String: Any]) in
      self.sendMessage(path: "/create_round_options", payload: payload)
    }

    Function("sendCreateRoundError") { (payload: [String: Any]) in
      self.sendMessage(path: "/create_round_error", payload: payload)
    }

    Function("stop") {
      self.session?.delegate = nil
    }

    OnDestroy {
      self.session?.delegate = nil
    }
  }

  private func setupSession() {
    sessionQueue.async { [sessionDelegate] in
      guard WCSession.isSupported() else {
        Self.log.error("WCSession not supported on this device")
        return
      }
      let s = WCSession.default
      if s.activationState == .activated {
        Self.log.info("session already activated")
        return
      }
      s.delegate = sessionDelegate
      Self.log.info("activating WCSession (state=\(s.activationState.rawValue))")
      s.activate()
    }
  }

  // MARK: - Outbound (phone -> watch)

  private func sendMessage(path: String, payload: [String: Any]) {
    guard let session, session.isReachable else {
      Self.log.warning("sendMessage \(path) skipped: not reachable")
      return
    }
    var message = payload
    message["path"] = path
    session.sendMessage(message, replyHandler: nil) { _ in }
    Self.log.info("sendMessage \(path) sent")
  }

  private func updateApplicationContext(path: String, payload: [String: Any]) {
    guard let session, session.activationState == .activated else {
      Self.log.warning("updateApplicationContext \(path) skipped: not activated")
      return
    }
    var message = payload
    message["path"] = path
    do {
      try session.updateApplicationContext(message)
      Self.log.info("updateApplicationContext \(path) sent")
    } catch {
      Self.log.error("updateApplicationContext \(path) failed: \(error.localizedDescription)")
    }
  }

  private func transferUserInfo(path: String, payload: [String: Any]) {
    guard let session, session.activationState == .activated else {
      Self.log.warning("transferUserInfo \(path) skipped: not activated")
      return
    }
    var message = payload
    message["path"] = path
    session.transferUserInfo(message)
    Self.log.info("transferUserInfo \(path) sent")
  }

  // MARK: - Inbound (watch -> phone)

  func handle(_ message: [String: Any]) {
    guard let path = message["path"] as? String else { return }
    Self.log.info("inbound \(path) from watch")
    let payload: [String: Any] = {
      if let nested = message["payload"] as? [String: Any] { return nested }
      var copy = message
      copy["path"] = nil
      return copy
    }()

    switch path {
    case "/score":
      sendEvent("onScore", payload)
    case "/location":
      sendEvent("onLocationUpdate", payload)
    case "/hole_entered":
      sendEvent("onHoleEntered", payload)
    case "/join_round":
      sendEvent("onJoinRound", payload)
    case "/sync_status":
      sendEvent("onSyncStatus", payload)
    case "/round_summary":
      sendEvent("onRoundSummary", payload)
    case "/start_round":
      sendEvent("onStartRound", payload)
    case "/open_round":
      sendEvent("onOpenRound", payload)
    case "/history_request":
      sendEvent("onHistoryRequest", payload)
    case "/qr_request":
      sendEvent("onQrRequest", payload)
    case "/create_round_options_request":
      sendEvent("onCreateRoundOptionsRequest", payload)
    case "/create_round_request":
      sendEvent("onCreateRoundRequest", payload)
    default:
      break
    }
  }
}

/// WCSessionDelegate requires NSObject; the Expo `Module` base class is not an
/// NSObject subclass, so the session delegate is a separate object that
/// forwards callbacks into `TybWatchRelay`.
private final class TybWatchSessionDelegate: NSObject, WCSessionDelegate {
  weak var relay: TybWatchRelay?

  init(relay: TybWatchRelay) {
    self.relay = relay
  }

  func session(
    _ session: WCSession,
    activationDidCompleteWith activationState: WCSessionActivationState,
    error: Error?
  ) {
    guard let relay else { return }
    if let error {
      TybWatchRelay.log.error("activation failed: \(error.localizedDescription)")
    }
    TybWatchRelay.log.info("activation completed: state=\(activationState.rawValue), reachable=\(session.isReachable)")
    if activationState == .activated {
      relay.sendEvent("onSyncStatus", ["status": "synced", "pending": 0])
    }
  }

  func sessionDidBecomeInactive(_ session: WCSession) {}

  func sessionDidDeactivate(_ session: WCSession) {
    session.activate()
  }

  func sessionReachabilityDidChange(_ session: WCSession) {
    guard let relay else { return }
    TybWatchRelay.log.info("reachability changed: reachable=\(session.isReachable)")
    relay.sendEvent(
      "onSyncStatus",
      ["status": session.isReachable ? "synced" : "offline", "pending": 0]
    )
  }

  func session(_ session: WCSession, didReceiveMessage message: [String: Any]) {
    relay?.handle(message)
  }

  func session(
    _ session: WCSession,
    didReceiveMessage message: [String: Any],
    replyHandler: @escaping ([String: Any]) -> Void
  ) {
    relay?.handle(message)
    replyHandler(["ok": true])
  }

  func session(_ session: WCSession, didReceiveUserInfo userInfo: [String: Any]) {
    relay?.handle(userInfo)
  }

  func session(
    _ session: WCSession,
    didReceiveApplicationContext applicationContext: [String: Any]
  ) {
    relay?.handle(applicationContext)
  }

  func session(_ session: WCSession, didFinish userInfoTransfer: WCSessionUserInfoTransfer, error: Error?) {
    guard let relay else { return }
    if let error {
      relay.sendEvent("onSyncStatus", ["status": "queued", "pending": 1])
    } else {
      relay.sendEvent("onSyncStatus", ["status": "synced", "pending": 0])
    }
  }
}
