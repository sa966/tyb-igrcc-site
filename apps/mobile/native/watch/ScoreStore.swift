import Foundation
import WatchConnectivity

/// The single source of truth for scores entered on the watch.
///
/// Holds the active round config (pushed from the phone), the current hole,
/// the per-player stroke entry state, and the round summary. Scores are queued
/// locally in `WatchConnectivityManager` and flushed the moment the paired
/// phone is reachable — mirroring the offline-first sync queue of the phone
/// app, just scoped to a handful of hole scores.
@MainActor
final class ScoreStore: ObservableObject {
  static let shared = ScoreStore()

  private static let configKey = "tyb.watch.active_round_config.v1"

  enum WatchScreen {
    case menu
    case scoring
    case history
    case qr
    case countdown
    case createRound
  }

  @Published var config: RoundConfig?
  @Published var currentPlayerId: String?
  @Published var currentStrokes: Int = 1
  @Published var syncStatus: SyncStatus = .offline
  @Published var pendingCount: Int = 0
  @Published var showingSummary = false
  @Published var celebrationActive = false
  @Published var summary: RoundSummary?
  @Published var screen: WatchScreen = .menu
  @Published var history: [HistoryRound] = []
  @Published var qr: QrPass?
  @Published var qrPasses: [QrPass] = []
  @Published var teeCountdown: TeeCountdown?
  @Published var createRoundSuggestedPlayers: [WatchPlayer] = []
  @Published var creatingRound = false
  @Published var createRoundError: String?
  /// Identifies the in-flight create-round request so a delayed response
  /// (or a timeout firing late) can't clobber a newer request's state.
  var lastCreateRoundRequestToken: UUID?

  /// True when the active round was created locally (phone was unreachable).
  /// The creation request is queued and will be synced when the phone reconnects.
  @Published var pendingSyncRound = false

  init() {
    if let data = UserDefaults.standard.data(forKey: Self.configKey),
       let saved = try? JSONDecoder().decode(RoundConfig.self, from: data) {
      config = saved
      if let first = saved.players.first { currentPlayerId = first.golferId }
      for player in saved.players {
        scoredHoles[player.golferId] = Array(repeating: nil, count: max(saved.holes.count, 18))
      }
    }
  }

  private func persist() {
    guard let config else { return }
    if let data = try? JSONEncoder().encode(config) {
      UserDefaults.standard.set(data, forKey: Self.configKey)
    }
  }

  /// Strokes per player per hole (`holes[hole-1]`), mirror of phone state.
  private(set) var scoredHoles: [String: [Int?]] = [:]
  /// Tracks a geofence-triggered hole entry so the UI can show the transition.
  @Published var lastEnteredHole: Int?

  private var summaryTotalStrokes = 0
  private var summaryToPar = 0

  var currentPlayer: WatchPlayer? {
    guard let config else { return nil }
    let id = currentPlayerId ?? config.players.first?.golferId
    return config.players.first { $0.golferId == id } ?? config.players.first
  }

  var currentHoleMeta: WatchHole? {
    guard let config else { return nil }
    return config.holes.indices.contains(config.currentHoleIndex - 1)
      ? config.holes[config.currentHoleIndex - 1]
      : nil
  }

  func apply(config newConfig: RoundConfig) {
    config = newConfig
    persist()
    if currentPlayerId == nil { currentPlayerId = newConfig.players.first?.golferId }
    for player in newConfig.players {
      if scoredHoles[player.golferId] == nil {
        scoredHoles[player.golferId] = Array(repeating: nil, count: max(newConfig.holes.count, 18))
      }
    }
    syncCurrentStrokes()
    // If the phone pushed a real round (not local), clear pending sync
    if !newConfig.roundId.hasPrefix("local_") {
      pendingSyncRound = false
    }
    if screen == .menu || screen == .createRound {
      creatingRound = false
      screen = .scoring
    }
  }

  func exitToMenu() {
    screen = .menu
  }

  func show(_ screen: WatchScreen) {
    self.screen = screen
  }

  func roundIsComplete() -> Bool {
    guard let config else { return false }
    for player in config.players {
      let holes = scoredHoles[player.golferId] ?? []
      for index in 0..<config.holes.count where index < holes.count {
        if holes[index] == nil { return false }
      }
    }
    return true
  }

  /// Fires the celebration + summary the moment the last hole is scored, either
  /// locally or via a remote `applyRemoteScore`. Only triggers at the last hole
  /// so a resumed already-complete round doesn't celebrate on config push.
  func maybeComplete() {
    guard let config, config.currentHoleIndex >= config.holes.count, roundIsComplete() else { return }
    computeSummary()
    celebrationActive = true
  }

  func player(_ id: String?) -> WatchPlayer? {
    config?.players.first { $0.golferId == id } ?? config?.players.first
  }

  func setCurrentPlayer(_ player: WatchPlayer) {
    currentPlayerId = player.golferId
    syncCurrentStrokes()
  }

  /// Persist a stroke value for the current player/hole into the local mirror.
  func commit(strokes: Int) {
    guard let config, let player = currentPlayer else { return }
    let hole = config.currentHoleIndex
    var holes = scoredHoles[player.golferId] ?? Array(repeating: nil, count: 18)
    if holes.indices.contains(hole - 1) { holes[hole - 1] = strokes }
    scoredHoles[player.golferId] = holes
    syncCurrentStrokes()
  }

  /// Apply a score that was persisted on the phone (watch stays in realtime
  /// lockstep). No-op for a mismatched round; never re-sends to the phone.
  func applyRemoteScore(playerId: String, hole: Int, strokes: Int) {
    guard config != nil else { return }
    let count = max(config?.holes.count ?? 18, 18)
    var holes = scoredHoles[playerId] ?? Array(repeating: nil, count: count)
    if holes.indices.contains(hole - 1) { holes[hole - 1] = strokes }
    scoredHoles[playerId] = holes
    if playerId == currentPlayerId {
      syncCurrentStrokes()
    }
    objectWillChange.send()
    maybeComplete()
  }

  func syncCurrentStrokes() {
    guard let config, let player = currentPlayer else {
      currentStrokes = 1
      return
    }
    let saved = scoredHoles[player.golferId]?[config.currentHoleIndex - 1]
    currentStrokes = saved ?? (config.currentHoleIndex > 1 ? 1 : 1)
  }

  func advanceTo(hole: Int) {
    guard var config else { return }
    config.hole = max(1, min(hole, max(1, config.holes.count)))
    self.config = config
    lastEnteredHole = nil
    syncCurrentStrokes()
  }

  func moveToNextHole() {
    guard let config else { return }
    if config.currentHoleIndex >= config.holes.count {
      maybeComplete()
    } else {
      advanceTo(hole: config.currentHoleIndex + 1)
    }
  }

  func dismissCelebration() {
    celebrationActive = false
  }

  func moveToPreviousHole() {
    guard let config else { return }
    advanceTo(hole: config.currentHoleIndex - 1)
  }

  func computeSummary() {
    guard let config else { return }
    var total = 0
    var par = 0
    for hole in 1...config.holes.count {
      for player in config.players {
        if let strokes = scoredHoles[player.golferId]?[hole - 1] {
          total += strokes
        }
      }
      if let holePar = config.holes[hole - 1].par {
        par += holePar
      }
    }
    summaryTotalStrokes = total
    summaryToPar = total - par
    summary = RoundSummary(
      roundId: config.roundId,
      totalStrokes: total,
      toPar: total - par,
      holes: config.holes.count,
      endedAt: ISO8601DateFormatter().string(from: Date())
    )
    showingSummary = true
  }

  func reset() {
    config = nil
    currentPlayerId = nil
    scoredHoles = [:]
    lastEnteredHole = nil
    summary = nil
    showingSummary = false
    celebrationActive = false
    summaryTotalStrokes = 0
    summaryToPar = 0
    pendingSyncRound = false
    screen = .menu
    UserDefaults.standard.removeObject(forKey: Self.configKey)
  }

  /// Create a round locally when the phone is unreachable.
  /// Uses standard 18-hole layout with par 72. The round will be synced to
  /// the backend once the phone reconnects.
  func createLocalRound(
    grouping: String,
    scoringFormat: String,
    holeType: String,
    teeColor: String,
    playerNames: [String] = []
  ) {
    let holes = Self.buildHoles(holeType: holeType)
    let roundId = "local_\(UUID().uuidString.prefix(8))"

    let groupLabel: String
    switch grouping {
    case "pair": groupLabel = "Pairs"
    case "team": groupLabel = "Team"
    default: groupLabel = "Solo"
    }

    let scoringLabel: String
    switch scoringFormat {
    case "stableford": scoringLabel = "Stableford"
    case "match": scoringLabel = "Match play"
    default: scoringLabel = "Stroke play"
    }

    let dateFormatter = DateFormatter()
    dateFormatter.dateFormat = "dd MMM yyyy"
    let dateLabel = dateFormatter.string(from: Date())

    // Build player list: "You" always first, then suggested players
    var allPlayers: [WatchPlayer] = [
      WatchPlayer(golferId: "local_self", name: "You", index: 12, grade: "C")
    ]
    for (i, name) in playerNames.enumerated() {
      allPlayers.append(WatchPlayer(golferId: "local_p\(i + 1)", name: name, index: 12, grade: "C"))
    }

    let newConfig = RoundConfig(
      roundId: roundId,
      name: "\(groupLabel) · \(scoringLabel) · \(dateLabel)",
      format: scoringFormat,
      hole: 1,
      holes: holes,
      players: allPlayers,
      startedAt: ISO8601DateFormatter().string(from: Date()),
      locationOptIn: false
    )

    apply(config: newConfig)
    pendingSyncRound = true
  }

  /// Called when the phone reconnects and the pending local round has been
  /// synced to the backend. Replaces the local round ID with the real one.
  func onRoundSynced(realRoundId: String) {
    guard var cfg = config else { return }
    // Rebuild config with the real round ID — RoundConfig is a struct, so
    // we need to reconstruct it. Since roundId is `let`, we create a new one.
    let synced = RoundConfig(
      roundId: realRoundId,
      name: cfg.name,
      format: cfg.format,
      hole: cfg.hole,
      holes: cfg.holes,
      players: cfg.players,
      startedAt: cfg.startedAt,
      locationOptIn: cfg.locationOptIn
    )
    config = synced
    pendingSyncRound = false
    persist()
  }

  // MARK: - Private helpers

  private static func buildHoles(holeType: String) -> [WatchHole] {
    // Standard 18-hole layout: total par 72
    let parPattern: [Int]    = [4, 4, 3, 5, 4, 4, 3, 5, 4, 4, 3, 5, 4, 4, 3, 5, 4, 4]
    let yardPattern: [Int]   = [380, 420, 180, 520, 390, 410, 200, 480, 360,
                                 400, 190, 500, 370, 430, 170, 490, 385, 415]

    let count: Int
    let startIdx: Int
    switch holeType {
    case "front_9": count = 9; startIdx = 0
    case "back_9":  count = 9; startIdx = 9
    default:        count = 18; startIdx = 0
    }

    return (0..<count).map { i in
      let idx = (startIdx + i) % 18
      return WatchHole(
        par: parPattern[idx],
        yards: yardPattern[idx],
        lat: nil, lng: nil, radiusMeters: nil,
        index: i + 1
      )
    }
  }
}
