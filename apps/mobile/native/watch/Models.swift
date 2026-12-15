import Foundation

// MARK: - Shared wire contract (mirrors apps/mobile/src/lib/watch-relay.ts)

/// Number/bool coercion helpers for dictionaries that cross the JS bridge.
/// JS numbers arrive as `NSNumber` (often double-typed), so plain `as? Int`
/// casts fail; these handle NSNumber/String forms defensively.
extension Dictionary where Key == String, Value == Any {
  func wsString(_ key: String) -> String? {
    if let s = self[key] as? String { return s }
    if let n = self[key] as? NSNumber { return n.stringValue }
    return nil
  }

  func wsInt(_ key: String) -> Int? {
    if let n = self[key] as? NSNumber { return n.intValue }
    if let s = self[key] as? String { return Int(s) }
    return nil
  }

  func wsBool(_ key: String) -> Bool {
    if let b = self[key] as? Bool { return b }
    if let n = self[key] as? NSNumber { return n.boolValue }
    return false
  }

  func wsDouble(_ key: String) -> Double? {
    if let n = self[key] as? NSNumber { return n.doubleValue }
    if let s = self[key] as? String { return Double(s) }
    return nil
  }

  func wsIntArray(_ key: String) -> [Int]? {
    guard let array = self[key] as? [Any] else { return nil }
    return array.compactMap { element in
      if let n = element as? NSNumber { return n.intValue }
      if let s = element as? String { return Int(s) }
      return nil
    }
  }
}

enum SyncStatus: String {
  case synced = "synced"
  case queued = "queued"
  case offline = "offline"
}

struct WatchPlayer: Identifiable, Codable {
  let golferId: String
  let name: String
  let index: Int
  let grade: String

  var id: String { golferId }

  init(golferId: String, name: String, index: Int, grade: String) {
    self.golferId = golferId
    self.name = name
    self.index = index
    self.grade = grade
  }

  init?(dictionary: [String: Any]) {
    guard let golferId = dictionary.wsString("golferId"),
          let name = dictionary.wsString("name"),
          let index = dictionary.wsInt("index"),
          let grade = dictionary.wsString("grade")
    else { return nil }
    self.init(golferId: golferId, name: name, index: index, grade: grade)
  }
}

struct WatchHole: Codable, Identifiable {
  let par: Int?
  let yards: Int?
  /// Optional geofence centre (lat/lng) + radius for hole auto-advance.
  let lat: Double?
  let lng: Double?
  let radiusMeters: Double?

  var id: Int { index }
  let index: Int

  var displayPar: Int { par ?? 0 }
  var name: String { "Hole \(index)" }

  init(par: Int?, yards: Int?, lat: Double?, lng: Double?, radiusMeters: Double?, index: Int) {
    self.par = par
    self.yards = yards
    self.lat = lat
    self.lng = lng
    self.radiusMeters = radiusMeters
    self.index = index
  }

  init?(dictionary: [String: Any]) {
    guard let index = dictionary.wsInt("index") else { return nil }
    self.init(
      par: dictionary.wsInt("par"),
      yards: dictionary.wsInt("yards"),
      lat: dictionary.wsDouble("lat"),
      lng: dictionary.wsDouble("lng"),
      radiusMeters: dictionary.wsDouble("radiusMeters"),
      index: index
    )
  }
}

struct RoundConfig: Codable {
  let roundId: String
  let name: String
  let format: String
  var hole: Int
  let holes: [WatchHole]
  let players: [WatchPlayer]
  let startedAt: String
  var locationOptIn: Bool

  var currentHoleIndex: Int { max(1, min(hole, max(1, holes.count))) }
  /// Derived from `locationOptIn`; the phone never streams, so the interval is
  /// always the conservative default unless a future contract overrides it.
  var locationEnabled: Bool { locationOptIn }
  var locationIntervalSeconds: Double { 20 }

  init(roundId: String, name: String, format: String, hole: Int, holes: [WatchHole], players: [WatchPlayer], startedAt: String, locationOptIn: Bool) {
    self.roundId = roundId
    self.name = name
    self.format = format
    self.hole = hole
    self.holes = holes
    self.players = players
    self.startedAt = startedAt
    self.locationOptIn = locationOptIn
  }

  init?(dictionary: [String: Any]) {
    guard let roundId = dictionary.wsString("roundId"),
          let name = dictionary.wsString("name"),
          let format = dictionary.wsString("format"),
          let hole = dictionary.wsInt("hole"),
          let startedAt = dictionary.wsString("startedAt")
    else { return nil }
    let holes = (dictionary["holes"] as? [[String: Any]])?.compactMap { WatchHole(dictionary: $0) }
    let players = (dictionary["players"] as? [[String: Any]])?.compactMap { WatchPlayer(dictionary: $0) }
    guard let holes, let players, !holes.isEmpty, !players.isEmpty else { return nil }
    self.init(
      roundId: roundId,
      name: name,
      format: format,
      hole: hole,
      holes: holes,
      players: players,
      startedAt: startedAt,
      locationOptIn: dictionary.wsBool("locationOptIn")
    )
  }
}

struct PendingScore: Codable, Identifiable {
  let localId: String
  let roundId: String
  let accountId: String
  let holeNumber: Int
  let strokes: Int
  let sentAt: String

  var id: String { localId }
}

struct RoundSummary: Codable {
  let roundId: String
  let totalStrokes: Int
  let toPar: Int
  let holes: Int
  let endedAt: String
}

// MARK: - Native event payloads

struct ScorePayload: Codable {
  let localId: String
  let roundId: String
  let accountId: String
  let holeNumber: Int
  let strokes: Int
  let sentAt: String
}

struct ScoreAckPayload: Codable {
  let localId: String
  let roundId: String
  let holeNumber: Int
  let accountId: String
  let ok: Bool
}

struct LocationPayload: Codable {
  let roundId: String
  let playerId: String
  let lat: Double
  let lng: Double
  let accuracy: Double
}

struct HoleEnteredPayload: Codable {
  let roundId: String
  let playerId: String
  let holeNumber: Int
}

/// Mirrors the phone's `WatchCreateRoundPayload` (apps/mobile/src/lib/watch-relay.ts)
/// — field names must match exactly, `jsonPayload` encodes them as-is (no
/// snake_case conversion).
struct CreateRoundPayload: Codable {
  let grouping: String // "individual" | "pair" | "team"
  let scoringFormat: String // "stroke" | "stableford" | "match"
  let holeType: String // "full_18" | "front_9" | "back_9"
  let startingHole: Int
  let teeColor: String
  let playerIds: [String]
}

// MARK: - Menu / companion payloads

/// A single past round for the watch game-history screen. Mirrors the phone's
/// `/history` contract: `{ roundId, name, date, status, players }`.
struct HistoryRound: Codable, Identifiable {
  let roundId: String
  let name: String
  let date: String
  let status: String
  let players: [String]
  /// Strokes-to-par for the holes the signed-in golfer has played, oldest
  /// first (e.g. `[-1, 0, 1]` = birdie, par, bogey). `nil` when the phone
  /// couldn't resolve a scorecard for this round yet.
  let trend: [Int]?

  var id: String { roundId }
  var isComplete: Bool { status == "complete" }

  init?(dictionary: [String: Any]) {
    guard let roundId = dictionary.wsString("roundId"),
          let name = dictionary.wsString("name")
    else { return nil }
    self.roundId = roundId
    self.name = name
    self.date = dictionary.wsString("date") ?? ""
    self.status = dictionary.wsString("status") ?? "active"
    self.players = (dictionary["players"] as? [String]) ?? []
    self.trend = dictionary.wsIntArray("trend")
  }
}

/// Starter-check / payment QR pass shown on the watch.
struct QrPass: Codable {
  let title: String
  let url: String

  init?(dictionary: [String: Any]) {
    guard let title = dictionary.wsString("title"),
          let url = dictionary.wsString("url")
    else { return nil }
    self.title = title
    self.url = url
  }
}

/// Tee-off countdown pushed after a booking is confirmed.
struct TeeCountdown: Codable {
  let bookingId: String
  let title: String
  let teeDate: String
  let teeTime: String
  let startsInSeconds: Int

  var startsAt: Date? {
    let formatter = DateFormatter()
    formatter.dateFormat = "yyyy-MM-dd'T'HH:mm"
    formatter.locale = Locale(identifier: "en_US_POSIX")
    return formatter.date(from: "\(teeDate)T\(teeTime)")
  }

  init?(dictionary: [String: Any]) {
    guard let bookingId = dictionary.wsString("bookingId"),
          let title = dictionary.wsString("title"),
          let teeDate = dictionary.wsString("teeDate"),
          let teeTime = dictionary.wsString("teeTime"),
          let startsInSeconds = dictionary.wsInt("startsInSeconds")
    else { return nil }
    self.bookingId = bookingId
    self.title = title
    self.teeDate = teeDate
    self.teeTime = teeTime
    self.startsInSeconds = startsInSeconds
  }
}
