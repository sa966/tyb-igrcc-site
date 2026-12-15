import SwiftUI
import OSLog

extension Color {
  /// TYB fairway green (palette.fairway[700]).
  static let fairway = Color(red: 0.122, green: 0.318, blue: 0.216)
  /// Signature fairway dark (palette.fairway[900]).
  static let fairwayDeep = Color(red: 0.071, green: 0.204, blue: 0.141)
  /// Accent gold (palette.gold[500]).
  static let tybGold = Color(red: 0.788, green: 0.588, blue: 0.169)
  /// Terracotta clay (palette.clay.DEFAULT) — over-par emphasis.
  static let tybClay = Color(red: 0.706, green: 0.278, blue: 0.122)
  /// On-brand "at par" green used only for the history trend dots — distinct
  /// from the sync-status green so the two never read as the same signal.
  static let tybParGreen = Color(red: 0.349, green: 0.851, blue: 0.541)
}

/// Shared dark fairway gradient behind every watch screen.
struct PremiumBackground: View {
  var body: some View {
    LinearGradient(
      colors: [.fairway, .fairwayDeep],
      startPoint: .top,
      endPoint: .bottom
    )
    .ignoresSafeArea()
  }
}

/// Root watch UI. Routes between the home menu, the live scoring screen, the
/// round-complete celebration/summary, and the companion screens (history,
/// starter QR, tee-off countdown). The celebration takes priority so a round
/// finish always lands on the confetti + summary flow.
struct ContentView: View {
  @EnvironmentObject private var store: ScoreStore

  private let log = Logger(subsystem: "com.tyb.watch", category: "ui")

  var body: some View {
    Group {
      if store.celebrationActive {
        CelebrationView()
      } else if store.showingSummary {
        SummaryView()
      } else {
        switch store.screen {
        case .menu:
          MenuView()
        case .scoring:
          ScoreEntryView()
        case .history:
          HistoryView()
        case .qr:
          QrView()
        case .countdown:
          CountdownView()
        case .createRound:
          CreateRoundView()
        }
      }
    }
    .frame(maxWidth: .infinity, maxHeight: .infinity)
    .background(PremiumBackground())
    .onAppear {
      log.info("ContentView rendered: screen=\(screenName) roundId=\(store.config?.roundId ?? "nil")")
      WatchConnectivityManager.shared.sendJoinRound()
    }
    .onChange(of: store.config?.roundId) { _, newValue in
      log.info("ContentView config changed: roundId=\(newValue ?? "nil")")
    }
    .onChange(of: store.celebrationActive) { _, active in
      log.info("celebrationActive changed: \(active)")
    }
  }

  private var screenName: String {
    if store.celebrationActive { return "celebration" }
    if store.showingSummary { return "summary" }
    switch store.screen {
    case .menu: return "menu"
    case .scoring: return "scoring"
    case .history: return "history"
    case .qr: return "qr"
    case .countdown: return "countdown"
    case .createRound: return "createRound"
    }
  }
}
