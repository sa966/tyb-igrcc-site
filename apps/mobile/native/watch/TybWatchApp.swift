import SwiftUI

@main
struct TybWatchApp: App {
  @StateObject private var store = ScoreStore.shared
  @StateObject private var connectivity = WatchConnectivityManager.shared

  init() {
    WatchConnectivityManager.shared.activate()
    registerObservers()
  }

  var body: some Scene {
    WindowGroup {
      ContentView()
        .environmentObject(store)
        .environmentObject(connectivity)
    }
  }

  // MARK: - Phone -> watch wiring

  private func registerObservers() {
    let center = NotificationCenter.default

    center.addObserver(forName: .tybRoundConfigReceived, object: nil, queue: .main) { [store] note in
      guard let config = note.object as? RoundConfig else { return }
      store.apply(config: config)
      LocationService.shared.configure(
        roundId: config.roundId,
        playerId: config.players.first?.golferId,
        holes: config.holes,
        enabled: config.locationEnabled,
        intervalSeconds: config.locationIntervalSeconds
      )
      WatchConnectivityManager.shared.sendJoinRound()
    }

    center.addObserver(forName: .tybHoleChanged, object: nil, queue: .main) { [store] note in
      guard let hole = note.userInfo?["hole"] as? Int else { return }
      store.advanceTo(hole: hole)
    }

    center.addObserver(forName: .tybScoreReceived, object: nil, queue: .main) { [store] note in
      guard let roundId = note.userInfo?["roundId"] as? String,
            let playerId = note.userInfo?["playerId"] as? String,
            let hole = note.userInfo?["hole"] as? Int,
            let strokes = note.userInfo?["strokes"] as? Int,
            store.config?.roundId == roundId
      else { return }
      store.applyRemoteScore(playerId: playerId, hole: hole, strokes: strokes)
    }

    center.addObserver(forName: .tybHoleEntered, object: nil, queue: .main) { [store] note in
      guard let hole = note.userInfo?["hole"] as? Int else { return }
      store.advanceTo(hole: hole)
    }

    center.addObserver(forName: .tybLocationConfigReceived, object: nil, queue: .main) { note in
      let enabled = note.userInfo?["enabled"] as? Bool ?? false
      let interval = note.userInfo?["intervalSeconds"] as? Double ?? 20
      LocationService.shared.locationEnabled = enabled
      LocationService.shared.locationInterval = interval
    }

    center.addObserver(forName: .tybSyncStatusChanged, object: nil, queue: .main) { [store] note in
      if let raw = note.userInfo?["status"] as? String,
         let status = SyncStatus(rawValue: raw) {
        store.syncStatus = status
      }
      store.pendingCount = note.userInfo?["pending"] as? Int ?? 0
    }

    center.addObserver(forName: .tybHistoryReceived, object: nil, queue: .main) { [store] note in
      store.history = (note.object as? [HistoryRound]) ?? []
      store.show(.history)
    }

    center.addObserver(forName: .tybQrReceived, object: nil, queue: .main) { [store] note in
      store.qr = note.object as? QrPass
      store.show(.qr)
    }

    center.addObserver(forName: .tybQrPassesReceived, object: nil, queue: .main) { [store] note in
      store.qrPasses = (note.object as? [QrPass]) ?? []
    }

    center.addObserver(forName: .tybTeeCountdownReceived, object: nil, queue: .main) { [store] note in
      store.teeCountdown = note.object as? TeeCountdown
      store.show(.countdown)
    }

    center.addObserver(forName: .tybCreateRoundOptionsReceived, object: nil, queue: .main) { [store] note in
      store.createRoundSuggestedPlayers = (note.object as? [WatchPlayer]) ?? []
    }

    center.addObserver(forName: .tybCreateRoundErrorReceived, object: nil, queue: .main) { [store] note in
      store.createRoundError = note.object as? String
      store.creatingRound = false
    }
  }
}
