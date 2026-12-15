import Foundation
import OSLog
import WatchConnectivity

/// WCSession relay + offline score queue (watch side).
///
/// The watch never talks to the backend. Every message goes to the paired
/// phone over WatchConnectivity; the phone's Expo app does the real network
/// and auth work. Reliable score delivery uses `transferUserInfo` (the system
/// queues and delivers it in the background), location uses
/// `updateApplicationContext` (latest-wins, so it never grows the queue), and
/// interactive requests use `sendMessage` when reachable.
final class WatchConnectivityManager: NSObject, ObservableObject, WCSessionDelegate {
  static let shared = WatchConnectivityManager()

  @Published var isReachable = false

  private let log = Logger(subsystem: "com.tyb.watch", category: "session")

  // MARK: - Paths (mirror of apps/mobile/modules/phone)

  private enum Path {
    static let score = "/score"
    static let scoreAck = "/score_ack"
    static let location = "/location"
    static let holeEntered = "/hole_entered"
    static let joinRound = "/join_round"
    static let roundSummary = "/round_summary"
    static let roundConfig = "/round_config"
    static let syncStatus = "/sync_status"
    static let hole = "/hole"
    static let locationConfig = "/location_config"
    static let summary = "/summary"
    static let ping = "/ping"
    static let startRound = "/start_round"
    static let openRound = "/open_round"
    static let historyRequest = "/history_request"
    static let qrRequest = "/qr_request"
    static let history = "/history"
    static let qr = "/qr"
    static let qrPasses = "/qr_passes"
    static let teeCountdown = "/tee_countdown"
    static let createRoundOptionsRequest = "/create_round_options_request"
    static let createRoundRequest = "/create_round_request"
    static let createRoundOptions = "/create_round_options"
    static let createRoundError = "/create_round_error"
  }

  private enum Key {
    static let pending = "tyb.watch.pending_scores.v1"
  }

  private var session: WCSession? { WCSession.isSupported() ? WCSession.default : nil }
  private let sessionQueue = DispatchQueue(label: "tyb.watch.wcsession")
  private var pending: [PendingScore] = []
  /// Queued round creation request for offline-first: sent to the phone once
  /// reachability is restored.
  private var pendingRoundPayload: [String: Any]?

  // MARK: - Lifecycle

  private override init() {
    super.init()
    loadPending()
  }

  func activate() {
    sessionQueue.async { [weak self] in
      guard let self, let session = self.session, session.activationState != .activated else { return }
      self.log.info("activating WCSession")
      session.delegate = self
      session.activate()
    }
  }

  // MARK: - Offline queue

  private func loadPending() {
    if let data = UserDefaults.standard.data(forKey: Key.pending),
       let decoded = try? JSONDecoder().decode([PendingScore].self, from: data) {
      pending = decoded
    }
  }

  private func savePending() {
    if let data = try? JSONEncoder().encode(pending) {
      UserDefaults.standard.set(data, forKey: Key.pending)
    }
  }

  func enqueue(score: PendingScore) {
    pending.append(score)
    savePending()
    flush()
  }

  func removeAcknowledged(localId: String) {
    pending.removeAll { $0.localId == localId }
    savePending()
    if let session, session.isReachable {
      emit(syncStatus: .synced, pending: pending.count)
    } else {
      emit(syncStatus: .queued, pending: pending.count)
    }
  }

  func flush() {
    guard let session, session.activationState == .activated else { return }
    for score in pending {
      if session.isReachable {
        var message = scorePayload(score)
        message["path"] = Path.score
        session.sendMessage(message) { [weak self] _ in
          DispatchQueue.main.async { self?.removeAcknowledged(localId: score.localId) }
        } errorHandler: { [weak self] _ in
          self?.enqueue(score: score)
        }
      } else {
        transferUserInfo(path: Path.score, payload: scorePayload(score))
      }
    }
    emit(syncStatus: pending.isEmpty ? .synced : .queued, pending: pending.count)
  }

  func pendingCount() -> Int { pending.count }

  // MARK: - Outbound (watch -> phone)

  func sendJoinRound() {
    sendMessage(path: Path.joinRound, payload: [:])
  }

  func sendScore(roundId: String, playerId: String, hole: Int, strokes: Int) {
    let score = PendingScore(
      localId: UUID().uuidString,
      roundId: roundId,
      accountId: playerId,
      holeNumber: hole,
      strokes: strokes,
      sentAt: ISO8601DateFormatter().string(from: Date())
    )
    guard let session, session.isReachable else {
      enqueue(score: score)
      return
    }
    var message = scorePayload(score)
    message["path"] = Path.score
    session.sendMessage(message) { [weak self] _ in
      DispatchQueue.main.async { self?.removeAcknowledged(localId: score.localId) }
    } errorHandler: { [weak self] _ in
      self?.enqueue(score: score)
    }
  }

  func sendLocation(_ payload: LocationPayload) {
    updateApplicationContext(path: Path.location, payload: jsonPayload(payload))
  }

  func sendHoleEntered(roundId: String, playerId: String, holeNumber: Int) {
    let payload = HoleEnteredPayload(roundId: roundId, playerId: playerId, holeNumber: holeNumber)
    sendMessage(path: Path.holeEntered, payload: jsonPayload(payload))
  }

  func sendRoundSummary(_ summary: RoundSummary) {
    transferUserInfo(path: Path.roundSummary, payload: jsonPayload(summary))
  }

  func sendSyncStatus(_ status: SyncStatus, pending: Int) {
    sendMessage(path: Path.syncStatus, payload: ["status": status.rawValue, "pending": pending])
  }

  func sendStartRound() {
    sendMessage(path: Path.startRound, payload: [:])
  }

  func sendOpenRound(roundId: String) {
    sendMessage(path: Path.openRound, payload: ["roundId": roundId])
  }

  func sendHistoryRequest() {
    sendMessage(path: Path.historyRequest, payload: [:])
  }

  func sendQrRequest() {
    sendMessage(path: Path.qrRequest, payload: [:])
  }

  func sendCreateRoundOptionsRequest() {
    // `sendMessage` silently drops the request whenever isReachable is false
    // (very common between paired simulators, and not rare on real devices
    // either) with nothing to show the user and nothing to retry it later —
    // exactly the "stuck on Starting…" symptom. `transferUserInfo` is the
    // queued, reliable channel already used elsewhere in this file for
    // one-shot requests that must actually arrive.
    transferUserInfo(path: Path.createRoundOptionsRequest, payload: [:])
  }

  func sendCreateRoundRequest(_ payload: CreateRoundPayload) {
    transferUserInfo(path: Path.createRoundRequest, payload: jsonPayload(payload))
  }

  /// Queue a round creation request so it can be sent to the phone when it
  /// reconnects. Called when the watch creates a round locally (offline-first).
  func queueRoundForSync(_ payload: CreateRoundPayload) {
    pendingRoundPayload = jsonPayload(payload)
  }

  /// Flush any pending round creation request to the phone. Called when
  /// WCSession reachability is restored.
  func flushPendingRound() {
    guard let payload = pendingRoundPayload else { return }
    pendingRoundPayload = nil
    transferUserInfo(path: Path.createRoundRequest, payload: payload)
    log.info("flushed pending round creation request to phone")
  }

  // MARK: - Low-level send helpers

  private func sendMessage(path: String, payload: [String: Any]) {
    guard let session, session.isReachable else {
      log.warning("sendMessage \(path) skipped: not reachable")
      return
    }
    var message = payload
    message["path"] = path
    session.sendMessage(message, replyHandler: nil) { _ in }
    log.info("sendMessage \(path) sent")
  }

  private func updateApplicationContext(path: String, payload: [String: Any]) {
    guard let session, session.activationState == .activated else {
      log.warning("updateApplicationContext \(path) skipped: not activated")
      return
    }
    var message = payload
    message["path"] = path
    do {
      try session.updateApplicationContext(message)
      log.info("updateApplicationContext \(path) sent")
    } catch {
      log.error("updateApplicationContext \(path) failed: \(error.localizedDescription)")
    }
  }

  private func transferUserInfo(path: String, payload: [String: Any]) {
    guard let session, session.activationState == .activated else {
      log.warning("transferUserInfo \(path) skipped: not activated")
      return
    }
    var message = payload
    message["path"] = path
    session.transferUserInfo(message)
    log.info("transferUserInfo \(path) sent")
  }

  private func scorePayload(_ score: PendingScore) -> [String: Any] {
    [
      "localId": score.localId,
      "roundId": score.roundId,
      "accountId": score.accountId,
      "holeNumber": score.holeNumber,
      "strokes": score.strokes,
      "sentAt": score.sentAt,
    ]
  }

  private func jsonPayload<T: Encodable>(_ value: T) -> [String: Any] {
    guard let data = try? JSONEncoder().encode(value),
          let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
      return [:]
    }
    return object
  }

  private func emit(syncStatus status: SyncStatus, pending: Int) {
    DispatchQueue.main.async { [weak self] in
      NotificationCenter.default.post(
        name: .tybSyncStatusChanged,
        object: nil,
        userInfo: ["status": status.rawValue, "pending": pending]
      )
    }
  }

  // MARK: - Inbound (phone -> watch)

  private func handle(_ message: [String: Any]) {
    guard let path = message["path"] as? String else { return }
    log.info("inbound \(path) from phone")
    switch path {
    case Path.roundConfig:
      let dict = payload(from: message)
      if let config = RoundConfig(dictionary: dict) {
        log.info("round_config built: roundId=\(config.roundId) name=\(config.name) players=\(config.players.count) holes=\(config.holes.count)")
        NotificationCenter.default.post(name: .tybRoundConfigReceived, object: config)
      } else {
        log.error("round_config build FAILED; keys=\(dict.keys.sorted().joined(separator: ","))")
      }
    case Path.scoreAck:
      if let localId = message["localId"] as? String {
        removeAcknowledged(localId: localId)
      }
    case Path.hole:
      if let roundId = message["roundId"] as? String, let hole = message["holeNumber"] as? Int {
        NotificationCenter.default.post(name: .tybHoleChanged, object: nil, userInfo: ["roundId": roundId, "hole": hole])
      }
    case Path.score:
      if let roundId = message.wsString("roundId"),
         let playerId = message.wsString("accountId"),
         let hole = message.wsInt("holeNumber"),
         let strokes = message.wsInt("strokes") {
        log.info("inbound /score: roundId=\(roundId) player=\(playerId) hole=\(hole) strokes=\(strokes)")
        NotificationCenter.default.post(
          name: .tybScoreReceived,
          object: nil,
          userInfo: ["roundId": roundId, "playerId": playerId, "hole": hole, "strokes": strokes]
        )
      }
    case Path.locationConfig:
      let enabled = message["enabled"] as? Bool ?? false
      let interval = message["intervalSeconds"] as? Double ?? 20
      NotificationCenter.default.post(name: .tybLocationConfigReceived, object: nil, userInfo: ["enabled": enabled, "intervalSeconds": interval])
    case Path.syncStatus:
      if let raw = message["status"] as? String, let status = SyncStatus(rawValue: raw) {
        emit(syncStatus: status, pending: message["pending"] as? Int ?? 0)
      }
    case Path.ping:
      sendMessage(path: Path.ping, payload: ["pong": true])
    case Path.history:
      let dict = payload(from: message)
      if let rounds = (dict["rounds"] as? [[String: Any]])?.compactMap({ HistoryRound(dictionary: $0) }) {
        log.info("inbound /history: \(rounds.count) rounds")
        NotificationCenter.default.post(name: .tybHistoryReceived, object: rounds)
      } else {
        log.error("inbound /history build FAILED")
      }
    case Path.qr:
      let dict = payload(from: message)
      if let qr = QrPass(dictionary: dict) {
        log.info("inbound /qr: \(qr.title)")
        NotificationCenter.default.post(name: .tybQrReceived, object: qr)
      } else {
        log.error("inbound /qr build FAILED")
      }
    case Path.qrPasses:
      let dict = payload(from: message)
      let passes = (dict["passes"] as? [[String: Any]])?.compactMap({ QrPass(dictionary: $0) }) ?? []
      log.info("inbound /qr_passes: \(passes.count) passes")
      NotificationCenter.default.post(name: .tybQrPassesReceived, object: passes)
    case Path.teeCountdown:
      let dict = payload(from: message)
      if let countdown = TeeCountdown(dictionary: dict) {
        log.info("inbound /tee_countdown: startsIn=\(countdown.startsInSeconds)s")
        NotificationCenter.default.post(name: .tybTeeCountdownReceived, object: countdown)
      } else {
        log.error("inbound /tee_countdown build FAILED")
      }
    case Path.createRoundOptions:
      let dict = payload(from: message)
      let players = (dict["players"] as? [[String: Any]])?.compactMap { WatchPlayer(dictionary: $0) } ?? []
      log.info("inbound /create_round_options: \(players.count) suggested players")
      NotificationCenter.default.post(name: .tybCreateRoundOptionsReceived, object: players)
    case Path.createRoundError:
      let errorMessage = message.wsString("message") ?? "Couldn't create the round"
      log.error("inbound /create_round_error: \(errorMessage)")
      NotificationCenter.default.post(name: .tybCreateRoundErrorReceived, object: errorMessage)
    default:
      break
    }
  }

  private func payload(from message: [String: Any]) -> [String: Any] {
    if let nested = message["payload"] as? [String: Any] { return nested }
    var copy = message
    copy["path"] = nil
    return copy
  }

  // MARK: - WCSessionDelegate

  func session(_ session: WCSession, activationDidCompleteWith activationState: WCSessionActivationState, error: Error?) {
    if let error {
      log.error("activation failed: \(error.localizedDescription)")
    }
    log.info("activation completed: state=\(activationState.rawValue), reachable=\(session.isReachable)")
    if activationState == .activated {
      DispatchQueue.main.async { [weak self] in
        self?.isReachable = session.isReachable
        self?.flush()
        self?.sendJoinRound()
      }
    }
  }

  func sessionReachabilityDidChange(_ session: WCSession) {
    log.info("reachability changed: reachable=\(session.isReachable)")
    DispatchQueue.main.async { [weak self] in
      self?.isReachable = session.isReachable
      if session.isReachable {
        self?.flush()
        self?.sendJoinRound()
        self?.flushPendingRound()
      } else {
        self?.emit(syncStatus: .offline, pending: self?.pending.count ?? 0)
      }
    }
  }

  func session(_ session: WCSession, didReceiveMessage message: [String: Any]) {
    handle(message)
  }

  func session(_ session: WCSession, didReceiveMessage message: [String: Any], replyHandler: @escaping ([String: Any]) -> Void) {
    handle(message)
    replyHandler(["ok": true])
  }

  func session(_ session: WCSession, didReceiveUserInfo userInfo: [String: Any]) {
    handle(userInfo)
  }

  func session(_ session: WCSession, didReceiveApplicationContext applicationContext: [String: Any]) {
    handle(applicationContext)
  }

  func session(_ session: WCSession, didFinish userInfoTransfer: WCSessionUserInfoTransfer, error: Error?) {
    if let error {
      emit(syncStatus: .queued, pending: pending.count)
    }
  }
}

extension Notification.Name {
  static let tybRoundConfigReceived = Notification.Name("tyb.roundConfig")
  static let tybHoleChanged = Notification.Name("tyb.holeChanged")
  static let tybScoreReceived = Notification.Name("tyb.scoreReceived")
  static let tybLocationConfigReceived = Notification.Name("tyb.locationConfig")
  static let tybSyncStatusChanged = Notification.Name("tyb.syncStatus")
  static let tybHistoryReceived = Notification.Name("tyb.history")
  static let tybQrReceived = Notification.Name("tyb.qr")
  static let tybQrPassesReceived = Notification.Name("tyb.qrPasses")
  static let tybTeeCountdownReceived = Notification.Name("tyb.teeCountdown")
  static let tybCreateRoundOptionsReceived = Notification.Name("tyb.createRoundOptions")
  static let tybCreateRoundErrorReceived = Notification.Name("tyb.createRoundError")
}
