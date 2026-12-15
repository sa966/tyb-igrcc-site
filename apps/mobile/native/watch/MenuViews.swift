import SwiftUI

// MARK: - Watch ↔ phone connection indicator

/// Replaces a bare spinner during phone-relay waits (create-round, etc.) with
/// something that actually explains what's happening: watch — pulsing
/// transmission dots — a live green-check/red-x for `isReachable` — dots —
/// phone. Lets a golfer see at a glance whether the stall is "still trying"
/// (red x, expected to resolve once phones+watch are back in range) or
/// something else entirely (green check but still no response).
struct WatchPhoneLinkView: View {
  @ObservedObject private var connectivity = WatchConnectivityManager.shared
  @State private var pulse = false

  var body: some View {
    HStack(spacing: 7) {
      Image(systemName: "applewatch")
        .font(.system(size: 14, weight: .semibold))
        .foregroundColor(.white.opacity(0.85))

      transmissionDots

      ZStack {
        Circle()
          .fill(connectivity.isReachable ? Color.tybParGreen : Color.tybClay)
          .frame(width: 15, height: 15)
        Image(systemName: connectivity.isReachable ? "checkmark" : "xmark")
          .font(.system(size: 8, weight: .black))
          .foregroundColor(.white)
      }

      transmissionDots

      Image(systemName: "iphone")
        .font(.system(size: 14, weight: .semibold))
        .foregroundColor(.white.opacity(0.85))
    }
    .onAppear {
      withAnimation(.easeInOut(duration: 0.55).repeatForever(autoreverses: true)) {
        pulse = true
      }
    }
  }

  private var transmissionDots: some View {
    HStack(spacing: 2.5) {
      ForEach(0..<3, id: \.self) { i in
        Circle()
          .fill(Color.tybGold.opacity(connectivity.isReachable ? 0.9 : 0.35))
          .frame(width: 3, height: 3)
          .scaleEffect(pulse ? 1.0 : 0.35)
          .animation(
            .easeInOut(duration: 0.5).repeatForever(autoreverses: true).delay(Double(i) * 0.15),
            value: pulse
          )
      }
    }
  }
}

// MARK: - Home menu

/// Home screen: start a round, browse history, show the starter QR pass, and
/// surface the next tee-off countdown. Reachable from scoring via the home
/// button; a round in progress offers "Resume round".
struct MenuView: View {
  @EnvironmentObject private var store: ScoreStore

  var body: some View {
    VStack(spacing: 6) {
      HStack(spacing: 6) {
        Image(systemName: "figure.golf")
          .font(.system(size: 16, weight: .bold))
          .foregroundColor(.tybGold)
        Text("TYB GOLF")
          .font(.system(size: 12, weight: .heavy, design: .rounded))
          .tracking(1)
          .foregroundColor(.white)
        Spacer()
        syncDot
      }
      .padding(.top, 4)

      if store.config != nil {
        menuCard(icon: "flag.fill", title: "Resume round", subtitle: store.config?.name ?? "") {
          store.show(.scoring)
        }
      }

      if store.pendingSyncRound {
        HStack(spacing: 4) {
          Image(systemName: "arrow.triangle.2.circlepath")
            .font(.system(size: 8, weight: .semibold))
            .foregroundColor(.tybGold.opacity(0.7))
          Text("Will sync when phone connects")
            .font(.system(size: 8, weight: .medium))
            .foregroundColor(.white.opacity(0.5))
        }
        .padding(.vertical, 2)
      }

      if store.teeCountdown != nil {
        menuCard(icon: "timer", title: "Tee time", subtitle: "Next tee-off countdown") {
          store.show(.countdown)
        }
      }

      menuCard(icon: "flag.checkered", title: "Start a round", subtitle: "Set it up right here", primary: true) {
        store.createRoundError = nil
        store.show(.createRound)
        WatchConnectivityManager.shared.sendCreateRoundOptionsRequest()
      }

      menuCard(icon: "clock.arrow.circlepath", title: "Game history", subtitle: "Past rounds") {
        store.show(.history)
        WatchConnectivityManager.shared.sendHistoryRequest()
      }

      menuCard(icon: "qrcode", title: "Starter pass", subtitle: "Show to the starter") {
        store.show(.qr)
        WatchConnectivityManager.shared.sendQrRequest()
      }

      Spacer(minLength: 0)

      Text(store.pendingSyncRound ? "Offline round — will sync when phone connects"
           : store.config == nil ? "Waiting for phone… or start a round below." : "Synced to phone")
        .font(.system(size: 8))
        .foregroundColor(.white.opacity(0.55))
        .multilineTextAlignment(.center)
        .lineLimit(2)
    }
    .padding(.horizontal, 10)
    .padding(.vertical, 6)
  }

  private var syncDot: some View {
    HStack(spacing: 3) {
      Circle()
        .fill(store.syncStatus == .synced ? Color.green : store.syncStatus == .offline ? Color.red : Color.orange)
        .frame(width: 6, height: 6)
      Text(syncText)
        .font(.system(size: 8))
        .foregroundColor(.white.opacity(0.6))
    }
  }

  private var syncText: String {
    switch store.syncStatus {
    case .synced: return store.pendingCount == 0 ? "Live" : "\(store.pendingCount) queued"
    case .queued: return "\(store.pendingCount) queued"
    case .offline: return "Offline"
    }
  }

  /// `primary` marks the one card that starts a new round: a faint gold wash
  /// distinguishes it from the neutral glass cards without competing with the
  /// gold reserved for in-round strokes and the starter pass.
  private func menuCard(icon: String, title: String, subtitle: String, primary: Bool = false, action: @escaping () -> Void) -> some View {
    Button(action: action) {
      HStack(spacing: 8) {
        Image(systemName: icon)
          .font(.system(size: 14, weight: .bold))
          .foregroundColor(.tybGold)
          .frame(width: 30, height: 30)
          .background(Circle().fill(Color.white.opacity(0.10)))
        VStack(alignment: .leading, spacing: 1) {
          Text(title)
            .font(.system(size: 11, weight: .bold, design: .rounded))
            .foregroundColor(.white)
            .lineLimit(1)
          Text(subtitle)
            .font(.system(size: 8))
            .foregroundColor(.white.opacity(0.55))
            .lineLimit(1)
        }
        Spacer()
        Image(systemName: "chevron.right")
          .font(.system(size: 9, weight: .bold))
          .foregroundColor(.white.opacity(0.4))
      }
      .padding(.horizontal, 8)
      .frame(maxWidth: .infinity)
      .frame(height: 40)
      .background(
        RoundedRectangle(cornerRadius: 14)
          .fill(primary ? AnyShapeStyle(LinearGradient(colors: [Color.tybGold.opacity(0.22), Color.tybGold.opacity(0.08)], startPoint: .topLeading, endPoint: .bottomTrailing)) : AnyShapeStyle(Color.white.opacity(0.08)))
      )
      .overlay(RoundedRectangle(cornerRadius: 14).stroke(primary ? Color.tybGold.opacity(0.35) : Color.white.opacity(0.10), lineWidth: 1))
    }
    .buttonStyle(.plain)
  }
}

// MARK: - Game history

struct HistoryView: View {
  @EnvironmentObject private var store: ScoreStore

  var body: some View {
    VStack(spacing: 6) {
      header("Game history", back: { store.show(.menu) })

      if store.history.isEmpty {
        VStack(spacing: 6) {
          Spacer()
          Image(systemName: "clock.arrow.circlepath")
            .font(.system(size: 28))
            .foregroundColor(.white.opacity(0.4))
          Text("No rounds yet")
            .font(.system(size: 11, weight: .semibold))
            .foregroundColor(.white.opacity(0.6))
          Spacer()
        }
      } else {
        ScrollView {
          VStack(spacing: 5) {
            ForEach(store.history) { round in
              historyRow(round)
            }
          }
        }
      }
    }
    .padding(.horizontal, 10)
    .padding(.vertical, 6)
  }

  private func historyRow(_ round: HistoryRound) -> some View {
    Button {
      WatchConnectivityManager.shared.sendOpenRound(roundId: round.roundId)
    } label: {
      HStack(spacing: 8) {
        VStack(alignment: .leading, spacing: 1) {
          Text(round.name)
            .font(.system(size: 10, weight: .bold, design: .rounded))
            .foregroundColor(.white)
            .lineLimit(1)
          Text(dateText(round.date))
            .font(.system(size: 8))
            .foregroundColor(.white.opacity(0.55))
          if let trend = round.trend, !trend.isEmpty {
            trendDots(trend)
          }
        }
        Spacer()
        VStack(alignment: .trailing, spacing: 1) {
          Text(round.isComplete ? "Complete" : "In play")
            .font(.system(size: 10, weight: .heavy, design: .rounded))
            .foregroundColor(round.isComplete ? .tybGold : .green)
          if !round.players.isEmpty {
            Text("\(round.players.count) players")
              .font(.system(size: 8))
              .foregroundColor(.white.opacity(0.55))
          }
        }
      }
      .padding(.horizontal, 8)
      .frame(maxWidth: .infinity)
      .padding(.vertical, 7)
      .background(RoundedRectangle(cornerRadius: 12).fill(Color.white.opacity(0.08)))
    }
    .buttonStyle(.plain)
  }

  /// Birdie-to-bogey dot strip under a history row: gold for birdie-or-better,
  /// green for par, clay for bogey-or-worse — the same three-tier read as the
  /// grade colours, just scoped to one round's shape instead of a handicap.
  private func trendDots(_ trend: [Int]) -> some View {
    HStack(spacing: 3) {
      ForEach(Array(trend.enumerated()), id: \.offset) { _, diff in
        Circle()
          .fill(trendColor(diff))
          .frame(width: 5, height: 5)
      }
    }
    .padding(.top, 3)
  }

  private func trendColor(_ diff: Int) -> Color {
    if diff <= -1 { return .tybGold }
    if diff == 0 { return .tybParGreen }
    return .tybClay
  }

  private func dateText(_ iso: String) -> String {
    guard let date = ISO8601DateFormatter().date(from: iso) else { return iso }
    let formatter = DateFormatter()
    formatter.dateFormat = "d MMM"
    return formatter.string(from: date)
  }

  private func header(_ title: String, back: @escaping () -> Void) -> some View {
    HStack(spacing: 6) {
      Button {
        back()
      } label: {
        Image(systemName: "chevron.left")
          .font(.system(size: 11, weight: .bold))
          .foregroundColor(.tybGold)
          .frame(width: 26, height: 26)
          .background(Circle().fill(Color.white.opacity(0.10)))
      }
      .buttonStyle(.plain)
      Text(title.uppercased())
        .font(.system(size: 11, weight: .heavy, design: .rounded))
        .tracking(0.6)
        .foregroundColor(.white)
      Spacer()
    }
    .padding(.bottom, 2)
  }
}

// MARK: - Starter QR pass

struct QrView: View {
  @EnvironmentObject private var store: ScoreStore

  var body: some View {
    VStack(spacing: 6) {
      header("Starter pass")

      if let qr = store.qrPasses.first ?? store.qr, let image = QRGenerator.make(from: qr.url) {
        Spacer()
        Image(uiImage: image)
          .interpolation(.none)
          .resizable()
          .scaledToFit()
          .frame(width: 110, height: 110)
          .padding(6)
          .background(Color.white)
          .cornerRadius(10)
          .overlay(alignment: .topLeading) {
            CornerBracket(corner: .topLeading)
              .stroke(Color.tybGold, lineWidth: 2)
              .frame(width: 14, height: 14)
              .offset(x: -6, y: -6)
          }
          .overlay(alignment: .bottomTrailing) {
            CornerBracket(corner: .bottomTrailing)
              .stroke(Color.tybGold, lineWidth: 2)
              .frame(width: 14, height: 14)
              .offset(x: 6, y: 6)
          }
        Text(qr.title)
          .font(.system(size: 11, weight: .bold, design: .rounded))
          .foregroundColor(.tybGold)
          .lineLimit(1)
        if store.qrPasses.count > 1 {
          Text("+\(store.qrPasses.count - 1) more upcoming")
            .font(.system(size: 8, weight: .semibold))
            .foregroundColor(.white.opacity(0.6))
        } else {
          Text("Show to the starter")
            .font(.system(size: 8))
            .foregroundColor(.white.opacity(0.6))
        }
        Spacer()
      } else {
        VStack(spacing: 6) {
          Spacer()
          Image(systemName: "qrcode")
            .font(.system(size: 28))
            .foregroundColor(.white.opacity(0.4))
          Text("No active booking")
            .font(.system(size: 11, weight: .semibold))
            .foregroundColor(.white.opacity(0.6))
          Spacer()
        }
      }
    }
    .padding(.horizontal, 10)
    .padding(.vertical, 6)
  }

  private func header(_ title: String) -> some View {
    HStack(spacing: 6) {
      Button {
        store.show(.menu)
      } label: {
        Image(systemName: "chevron.left")
          .font(.system(size: 11, weight: .bold))
          .foregroundColor(.tybGold)
          .frame(width: 26, height: 26)
          .background(Circle().fill(Color.white.opacity(0.10)))
      }
      .buttonStyle(.plain)
      Text(title.uppercased())
        .font(.system(size: 11, weight: .heavy, design: .rounded))
        .tracking(0.6)
        .foregroundColor(.white)
      Spacer()
    }
    .padding(.bottom, 2)
  }
}

/// A two-sided "L" mark used on opposite corners of the starter-pass QR card,
/// echoing the membership-ring gold accent without boxing the code in a full
/// border that could interfere with scanning.
private struct CornerBracket: Shape {
  enum Corner { case topLeading, bottomTrailing }
  var corner: Corner

  func path(in rect: CGRect) -> Path {
    var path = Path()
    switch corner {
    case .topLeading:
      path.move(to: CGPoint(x: 0, y: rect.height))
      path.addLine(to: CGPoint(x: 0, y: 0))
      path.addLine(to: CGPoint(x: rect.width, y: 0))
    case .bottomTrailing:
      path.move(to: CGPoint(x: 0, y: rect.height))
      path.addLine(to: CGPoint(x: rect.width, y: rect.height))
      path.addLine(to: CGPoint(x: rect.width, y: 0))
    }
    return path
  }
}

// MARK: - Create a round (on-watch)

/// Lets a golfer set up and start a round entirely from the watch — grouping,
/// scoring format, hole type, tee colour and up to 3 suggested playing
/// partners — instead of the old flow that just handed off to the phone's
/// play-setup screen. Mirrors the phone's own defaults/labels
/// (apps/mobile/src/app/player/play-setup.tsx) so a round started here reads
/// identically once it lands in the app.
struct CreateRoundView: View {
  @EnvironmentObject private var store: ScoreStore

  @State private var grouping = "individual"
  @State private var scoringFormat = "stroke"
  @State private var holeType = "full_18"
  @State private var teeColor = "White"
  @State private var selectedPlayerIds: Set<String> = []

  private let teeColors = ["White", "Yellow", "Blue", "Red"]

  var body: some View {
    ScrollView {
      VStack(spacing: 10) {
        header

        section("Format") {
          segmented(
            options: [("individual", "Solo"), ("pair", "Pairs"), ("team", "Team")],
            selection: $grouping
          )
          segmented(
            options: [("stroke", "Stroke"), ("stableford", "Stbfd"), ("match", "Match")],
            selection: $scoringFormat
          )
        }

        section("Holes") {
          segmented(
            options: [("full_18", "18"), ("front_9", "Front 9"), ("back_9", "Back 9")],
            selection: $holeType
          )
        }

        section("Tee") {
          Button {
            let nextIndex = (teeColors.firstIndex(of: teeColor) ?? 0) + 1
            teeColor = teeColors[nextIndex % teeColors.count]
          } label: {
            HStack(spacing: 8) {
              Circle().fill(teeDotColor(teeColor)).frame(width: 12, height: 12)
              Text(teeColor)
                .font(.system(size: 12, weight: .bold, design: .rounded))
                .foregroundColor(.white)
              Spacer()
              Image(systemName: "arrow.triangle.2.circlepath")
                .font(.system(size: 10, weight: .bold))
                .foregroundColor(.white.opacity(0.5))
            }
            .padding(.horizontal, 10)
            .frame(height: 32)
            .background(RoundedRectangle(cornerRadius: 12).fill(Color.white.opacity(0.08)))
          }
          .buttonStyle(.plain)
        }

        section(store.createRoundSuggestedPlayers.isEmpty ? "Players" : "Suggested players") {
          if store.createRoundSuggestedPlayers.isEmpty {
            Text("Playing alone")
              .font(.system(size: 10, weight: .semibold))
              .foregroundColor(.white.opacity(0.6))
          } else {
            VStack(spacing: 6) {
              ForEach(store.createRoundSuggestedPlayers) { player in
                playerRow(player)
              }
            }
            if selectedPlayerIds.isEmpty {
              Text("No one selected — playing alone")
                .font(.system(size: 8.5))
                .foregroundColor(.white.opacity(0.5))
            }
          }
        }

        if store.creatingRound || store.createRoundError != nil {
          WatchPhoneLinkView()
            .padding(.vertical, 2)
        }

        if let error = store.createRoundError {
          Text(error)
            .font(.system(size: 9, weight: .semibold))
            .foregroundColor(.tybClay)
            .multilineTextAlignment(.center)
        }

        Button {
          submit()
        } label: {
          HStack(spacing: 6) {
            Text(store.creatingRound ? "Starting…" : "Start round")
              .font(.system(size: 12, weight: .bold))
              .foregroundColor(.fairwayDeep)
          }
          .frame(maxWidth: .infinity)
          .frame(height: 34)
          .background(Capsule().fill(Color.tybGold))
        }
        .buttonStyle(.plain)
        .disabled(store.creatingRound)
        .opacity(store.creatingRound ? 0.7 : 1)
        .padding(.bottom, 6)
      }
      .padding(.horizontal, 10)
      .padding(.top, 6)
    }
  }

  private var header: some View {
    HStack(spacing: 6) {
      Button {
        store.show(.menu)
      } label: {
        Image(systemName: "chevron.left")
          .font(.system(size: 11, weight: .bold))
          .foregroundColor(.tybGold)
          .frame(width: 26, height: 26)
          .background(Circle().fill(Color.white.opacity(0.10)))
      }
      .buttonStyle(.plain)
      Text("NEW ROUND")
        .font(.system(size: 11, weight: .heavy, design: .rounded))
        .tracking(0.6)
        .foregroundColor(.white)
      Spacer()
    }
  }

  private func section<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
    VStack(alignment: .leading, spacing: 5) {
      Text(title.uppercased())
        .font(.system(size: 8, weight: .bold, design: .rounded))
        .tracking(0.6)
        .foregroundColor(.white.opacity(0.5))
      content()
    }
  }

  private func segmented(options: [(id: String, label: String)], selection: Binding<String>) -> some View {
    HStack(spacing: 4) {
      ForEach(options, id: \.id) { option in
        let active = selection.wrappedValue == option.id
        Button {
          selection.wrappedValue = option.id
        } label: {
          Text(option.label)
            .font(.system(size: 9, weight: .bold, design: .rounded))
            .foregroundColor(active ? .fairwayDeep : .white)
            .frame(maxWidth: .infinity)
            .frame(height: 26)
            .background(Capsule().fill(active ? Color.tybGold : Color.white.opacity(0.10)))
        }
        .buttonStyle(.plain)
      }
    }
  }

  private func playerRow(_ player: WatchPlayer) -> some View {
    let active = selectedPlayerIds.contains(player.golferId)
    return Button {
      if active {
        selectedPlayerIds.remove(player.golferId)
      } else {
        selectedPlayerIds.insert(player.golferId)
      }
    } label: {
      HStack(spacing: 8) {
        Text(initials(player.name))
          .font(.system(size: 10, weight: .heavy, design: .rounded))
          .foregroundColor(active ? .fairwayDeep : .white)
          .frame(width: 24, height: 24)
          .background(Circle().fill(active ? Color.tybGold : Color.white.opacity(0.14)))
        Text(player.name)
          .font(.system(size: 10.5, weight: .semibold))
          .foregroundColor(.white)
          .lineLimit(1)
        Spacer()
        if active {
          Image(systemName: "checkmark.circle.fill")
            .font(.system(size: 13))
            .foregroundColor(.tybGold)
        }
      }
      .padding(.horizontal, 8)
      .frame(height: 34)
      .background(RoundedRectangle(cornerRadius: 10).fill(Color.white.opacity(active ? 0.10 : 0.06)))
    }
    .buttonStyle(.plain)
  }

  private func initials(_ name: String) -> String {
    let parts = name.split(separator: " ").map(String.init)
    let first = parts.first?.prefix(1) ?? ""
    let last = parts.count > 1 ? (parts.last?.prefix(1) ?? "") : ""
    return (first + last).uppercased()
  }

  private func teeDotColor(_ name: String) -> Color {
    switch name {
    case "Yellow": return .yellow
    case "Blue": return .blue
    case "Red": return .tybClay
    default: return .white
    }
  }

  private func submit() {
    store.createRoundError = nil
    store.creatingRound = true
    let requestToken = UUID()
    store.lastCreateRoundRequestToken = requestToken
    WatchConnectivityManager.shared.sendCreateRoundRequest(
      CreateRoundPayload(
        grouping: grouping,
        scoringFormat: scoringFormat,
        holeType: holeType,
        startingHole: 1,
        teeColor: teeColor,
        playerIds: Array(selectedPlayerIds)
      )
    )
    // If the phone doesn't respond in 5 seconds, fall back to a local round
    // (offline-first). The creation request will be queued and synced when
    // the phone reconnects.
    DispatchQueue.main.asyncAfter(deadline: .now() + 5) { [weak store] in
      guard let store, store.lastCreateRoundRequestToken == requestToken, store.creatingRound else { return }
      // Phone didn't respond — create locally
      let playerNames = store.createRoundSuggestedPlayers
        .filter { selectedPlayerIds.contains($0.golferId) }
        .map { $0.name }
      store.createLocalRound(
        grouping: grouping,
        scoringFormat: scoringFormat,
        holeType: holeType,
        teeColor: teeColor,
        playerNames: playerNames
      )
      // Queue the request for when the phone reconnects
      WatchConnectivityManager.shared.queueRoundForSync(
        CreateRoundPayload(
          grouping: grouping,
          scoringFormat: scoringFormat,
          holeType: holeType,
          startingHole: 1,
          teeColor: teeColor,
          playerIds: Array(selectedPlayerIds)
        )
      )
    }
  }
}

// MARK: - Tee-off countdown

struct CountdownView: View {
  @EnvironmentObject private var store: ScoreStore
  @State private var now = Date()
  private let timer = Timer.publish(every: 1, on: .main, in: .common).autoconnect()

  var body: some View {
    VStack(spacing: 6) {
      HStack(spacing: 6) {
        Button {
          store.show(.menu)
        } label: {
          Image(systemName: "chevron.left")
            .font(.system(size: 11, weight: .bold))
            .foregroundColor(.tybGold)
            .frame(width: 26, height: 26)
            .background(Circle().fill(Color.white.opacity(0.10)))
        }
        .buttonStyle(.plain)
        Text("TEE TIME".uppercased())
          .font(.system(size: 11, weight: .heavy, design: .rounded))
          .tracking(0.6)
          .foregroundColor(.white)
        Spacer()
      }
      .padding(.bottom, 2)

      Spacer()
      if let countdown = store.teeCountdown {
        Text(countdown.title)
          .font(.system(size: 10, weight: .semibold))
          .foregroundColor(.white.opacity(0.7))
          .lineLimit(1)
        Text(remainingText(countdown))
          .font(.system(size: 34, weight: .black, design: .rounded))
          .foregroundColor(.tybGold)
          .monospacedDigit()
          .onReceive(timer) { self.now = $0 }
        Text("\(countdown.teeDate) · \(countdown.teeTime)")
          .font(.system(size: 9))
          .foregroundColor(.white.opacity(0.6))
      } else {
        Text("No upcoming tee time")
          .font(.system(size: 11, weight: .semibold))
          .foregroundColor(.white.opacity(0.6))
      }
      Spacer()
    }
    .padding(.horizontal, 10)
    .padding(.vertical, 6)
  }

  private func remainingText(_ countdown: TeeCountdown) -> String {
    if let startsAt = countdown.startsAt {
      let seconds = max(Int(startsAt.timeIntervalSince(now)), 0)
      return Self.format(seconds: seconds)
    }
    return Self.format(seconds: countdown.startsInSeconds)
  }

  private static func format(seconds: Int) -> String {
    let hours = seconds / 3600
    let minutes = (seconds % 3600) / 60
    let secs = seconds % 60
    if hours > 0 {
      return String(format: "%02d:%02d:%02d", hours, minutes, secs)
    }
    return String(format: "%02d:%02d", minutes, secs)
  }
}

// MARK: - Round-complete celebration

struct CelebrationView: View {
  @EnvironmentObject private var store: ScoreStore

  var body: some View {
    ZStack {
      ConfettiField()
      VStack(spacing: 6) {
        Spacer()
        Image(systemName: "trophy.fill")
          .font(.system(size: 40))
          .foregroundColor(.tybGold)
        Text("ROUND COMPLETE")
          .font(.system(size: 12, weight: .heavy, design: .rounded))
          .tracking(0.8)
          .foregroundColor(.white)
        Text("Great golf today")
          .font(.system(size: 9))
          .foregroundColor(.white.opacity(0.7))
        if let summary = store.summary {
          Text("\(summary.totalStrokes) strokes · \(toParText(summary.toPar))")
            .font(.system(size: 16, weight: .heavy, design: .rounded))
            .foregroundColor(.tybGold)
            .monospacedDigit()
            .padding(.vertical, 4)
        }
        Button {
          store.dismissCelebration()
        } label: {
          Text("View summary")
            .font(.system(size: 11, weight: .bold))
            .foregroundColor(.fairwayDeep)
            .frame(width: 120, height: 30)
            .background(Capsule().fill(Color.tybGold))
        }
        .buttonStyle(.plain)
        Spacer()
      }
    }
  }

  private func toParText(_ toPar: Int) -> String {
    if toPar == 0 { return "E" }
    return toPar > 0 ? "+\(toPar)" : "\(toPar)"
  }
}

private struct ConfettiPiece: Identifiable {
  let id = UUID()
  var x: CGFloat
  var y: CGFloat
  var size: CGFloat
  var color: Color
  var delay: Double
  var duration: Double
  var rotation: Double
}

/// Lightweight confetti (CoreGraphics-free): coloured capsules that fall and
/// spin from the top, looping forever.
struct ConfettiField: View {
  private let pieces: [ConfettiPiece] = (0..<30).map { index in
    let colors: [Color] = [.tybGold, .white, Color(red: 0.30, green: 0.65, blue: 0.45), Color(red: 0.9, green: 0.55, blue: 0.2)]
    let random = [CGFloat.random(in: 0...1), CGFloat.random(in: 0...1), CGFloat.random(in: 0...1)]
    return ConfettiPiece(
      x: random[0],
      y: -0.15 - random[1] * 0.2,
      size: 4 + random[2] * 4,
      color: colors[index % colors.count],
      delay: Double(index % 10) * 0.18,
      duration: 2.4 + Double(index % 5) * 0.4,
      rotation: Double.random(in: -720...720)
    )
  }
  @State private var animating = false

  var body: some View {
    GeometryReader { geo in
      ForEach(Array(pieces.enumerated()), id: \.element.id) { _, piece in
        Circle()
          .fill(piece.color)
          .frame(width: piece.size, height: piece.size)
          .position(
            x: piece.x * geo.size.width,
            y: animating ? geo.size.height + 20 : piece.y * geo.size.height
          )
          .rotationEffect(.degrees(animating ? piece.rotation : 0))
          .opacity(animating ? 1 : 0)
          .animation(
            .linear(duration: piece.duration)
              .repeatForever(autoreverses: false)
              .delay(piece.delay),
            value: animating
          )
      }
    }
    .allowsHitTesting(false)
    .onAppear { animating = true }
  }
}

// MARK: - QR generation (pure Swift, no CoreImage on watchOS)

/// Self-contained QR Code generator (Model 2). Byte mode, error correction
/// level M, versions 1-6. CoreImage is unavailable on watchOS, so the whole
/// encoding (GF(256) Reed-Solomon, masking, penalty-based mask selection,
/// format info) is implemented here and validated against the reference
/// `qrcode` library (Python) and the ISO/IEC 18004 specification.
enum QRGenerator {
  /// Returns a UIImage containing the QR code for `text`, or nil if the text
  /// is too long for the supported versions (up to version 6, ~106 bytes).
  static func make(from text: String) -> UIImage? {
    guard let matrix = QRCodeEncoder.encode(text: text) else { return nil }
    return QRCodeEncoder.render(matrix)
  }
}

private enum QRCodeEncoder {
  // MARK: GF(256) arithmetic (generator polynomial 0x11D)

  private static let gfExp: [Int] = {
    var exp = [Int](repeating: 0, count: 512)
    var x = 1
    for i in 0..<255 {
      exp[i] = x
      x <<= 1
      if x & 0x100 != 0 { x ^= 0x11D }
    }
    for i in 255..<512 { exp[i] = exp[i - 255] }
    return exp
  }()

  private static let gfLog: [Int] = {
    var log = [Int](repeating: 0, count: 256)
    var x = 1
    for i in 0..<255 {
      log[x] = i
      x <<= 1
      if x & 0x100 != 0 { x ^= 0x11D }
    }
    return log
  }()

  private static func gfMul(_ a: Int, _ b: Int) -> Int {
    if a == 0 || b == 0 { return 0 }
    return gfExp[gfLog[a] + gfLog[b]]
  }

  private static func rsGenerator(degree: Int) -> [Int] {
    var result = [1]
    for i in 0..<degree {
      var next = [Int](repeating: 0, count: result.count + 1)
      for (j, c) in result.enumerated() {
        next[j] ^= c
        next[j + 1] ^= gfMul(c, gfExp[i])
      }
      result = next
    }
    return result
  }

  private static func rsRemainder(_ data: [Int], _ gen: [Int]) -> [Int] {
    var res = data + [Int](repeating: 0, count: gen.count - 1)
    for i in 0..<data.count {
      let f = res[i]
      if f != 0 {
        for j in 1..<gen.count {
          res[i + j] ^= gfMul(gen[j], f)
        }
      }
    }
    return Array(res[data.count...])
  }

  // MARK: Version tables (level M)

  /// Error correction codewords per block, versions 1-6.
  private static let eccPerBlock = [10, 16, 26, 18, 24, 16]

  /// Data codewords per block: (blockCount, dataCodewords) for versions 1-6.
  private static let blockCounts: [[(count: Int, data: Int)]] = [
    [(1, 16)],
    [(1, 28)],
    [(1, 44)],
    [(2, 32)],
    [(2, 43)],
    [(4, 27)],
  ]

  /// Alignment pattern centre coordinates for versions 2-6 (index: version-2).
  private static let alignPositions: [[Int]] = [
    [6, 18],
    [6, 22],
    [6, 26],
    [6, 30],
    [6, 34],
  ]

  private static func totalDataCodewords(_ version: Int) -> Int {
    var total = 0
    for (count, data) in blockCounts[version - 1] {
      total += count * data
    }
    return total
  }

  // MARK: Format info (BCH(15,5))

  private static func bchFormat(_ data5: Int) -> Int {
    let g = 0b10100110111
    var rem = data5 << 10
    for i in stride(from: 14, through: 10, by: -1) {
      if rem & (1 << i) != 0 {
        rem ^= g << (i - 10)
      }
    }
    return ((data5 << 10) | rem) ^ 0b101010000010010
  }

  // MARK: Core encoding

  /// Encodes `text` in byte mode at EC level M, returning the module matrix
  /// (row-major, `true` = dark) or nil if it doesn't fit versions 1-6.
  static func encode(text: String) -> [[Bool]]? {
    let bytes = Array(text.utf8)

    var version: Int?
    for v in 1...6 {
      let capacityBits = totalDataCodewords(v) * 8
      let needed = 4 + 8 + bytes.count * 8
      if needed <= capacityBits {
        version = v
        break
      }
    }
    guard let version else { return nil }
    let capacityBits = totalDataCodewords(version) * 8

    // Bit stream: mode 0100 (byte), char count (8 bits), data, terminator, pad.
    var bits: [Bool] = []
    bits.append(contentsOf: [false, true, false, false])
    for i in stride(from: 7, through: 0, by: -1) {
      bits.append((bytes.count >> i) & 1 == 1)
    }
    for byte in bytes {
      for i in stride(from: 7, through: 0, by: -1) {
        bits.append((byte >> i) & 1 == 1)
      }
    }
    let remaining = capacityBits - bits.count
    if remaining > 0 {
      bits.append(contentsOf: [Bool](repeating: false, count: min(4, remaining)))
    }
    while bits.count % 8 != 0 { bits.append(false) }
    var padByte = 0
    while bits.count < capacityBits {
      let value = padByte % 2 == 0 ? 0xEC : 0x11
      for i in stride(from: 7, through: 0, by: -1) {
        bits.append((value >> i) & 1 == 1)
      }
      padByte += 1
    }

    var codewords = [Int]()
    for i in stride(from: 0, to: bits.count, by: 8) {
      var byte = 0
      for b in bits[i..<(i + 8)] {
        byte = (byte << 1) | (b ? 1 : 0)
      }
      codewords.append(byte)
    }

    // Split into blocks and compute ECC.
    var blockData = [[Int]]()
    var index = 0
    for (count, data) in blockCounts[version - 1] {
      for _ in 0..<count {
        blockData.append(Array(codewords[index..<(index + data)]))
        index += data
      }
    }
    let eccLen = eccPerBlock[version - 1]
    let gen = rsGenerator(degree: eccLen)
    var blockEcc = [[Int]]()
    for block in blockData {
      blockEcc.append(rsRemainder(block, gen))
    }

    // Interleave data blocks, then ECC blocks.
    var interleaved = [Int]()
    let maxData = blockData.map { $0.count }.max() ?? 0
    for i in 0..<maxData {
      for block in blockData where i < block.count {
        interleaved.append(block[i])
      }
    }
    let maxEcc = blockEcc.map { $0.count }.max() ?? 0
    for i in 0..<maxEcc {
      for block in blockEcc where i < block.count {
        interleaved.append(block[i])
      }
    }

    var dataBits = [Bool]()
    for byte in interleaved {
      for i in stride(from: 7, through: 0, by: -1) {
        dataBits.append((byte >> i) & 1 == 1)
      }
    }

    // Build the matrix with function patterns.
    let size = 17 + 4 * version
    var modules = [[Bool]](repeating: [Bool](repeating: false, count: size), count: size)
    var isFunc = [[Bool]](repeating: [Bool](repeating: false, count: size), count: size)

    func setFunction(_ r: Int, _ c: Int, _ val: Bool) {
      modules[r][c] = val
      isFunc[r][c] = true
    }

    func drawFinder(_ r: Int, _ c: Int) {
      let pattern = [
        [true, true, true, true, true, true, true],
        [true, false, false, false, false, false, true],
        [true, false, true, true, true, false, true],
        [true, false, true, true, true, false, true],
        [true, false, true, true, true, false, true],
        [true, false, false, false, false, false, true],
        [true, true, true, true, true, true, true],
      ]
      for i in 0..<7 {
        for j in 0..<7 {
          setFunction(r + i, c + j, pattern[i][j])
        }
      }
      // Separator ring (in-bounds cells only).
      for dr in -1...7 {
        for dc in -1...7 {
          if r + dr >= 0 && r + dr < size && c + dc >= 0 && c + dc < size {
            if dr < 0 || dc < 0 || dr > 6 || dc > 6 {
              setFunction(r + dr, c + dc, false)
            }
          }
        }
      }
    }

    drawFinder(0, 0)
    drawFinder(0, size - 7)
    drawFinder(size - 7, 0)

    // Timing patterns.
    for i in 8..<(size - 8) {
      setFunction(6, i, i % 2 == 0)
      setFunction(i, 6, i % 2 == 0)
    }

    // Alignment patterns.
    if version >= 2 {
      let positions = alignPositions[version - 2]
      let n = positions.count
      for i in 0..<n {
        for j in 0..<n {
          if (i == 0 && j == 0) || (i == 0 && j == n - 1) || (i == n - 1 && j == 0) {
            continue
          }
          for dr in -2...2 {
            for dc in -2...2 {
              setFunction(positions[i] + dr, positions[j] + dc, max(abs(dr), abs(dc)) != 1)
            }
          }
        }
      }
    }

    // Reserve format-info cells before placing data.
    for c in 0..<6 { setFunction(8, c, false) }
    setFunction(8, 7, false)
    setFunction(8, 8, false)
    setFunction(7, 8, false)
    for r in stride(from: 5, through: 0, by: -1) { setFunction(r, 8, false) }
    for c in stride(from: size - 1, through: size - 8, by: -1) { setFunction(8, c, false) }
    for r in (size - 7)..<size { setFunction(r, 8, false) }
    setFunction(size - 8, 8, false) // dark module cell

    // Place data modules (zigzag, skipping function modules).
    var bitIndex = 0
    var right = size - 1
    while right >= 1 {
      if right == 6 { right = 5 }
      for vert in 0..<size {
        let upward = ((right + 1) & 2) == 0
        let y = upward ? size - 1 - vert : vert
        for j in 0..<2 {
          let x = right - j
          if !isFunc[y][x] && bitIndex < dataBits.count {
            modules[y][x] = dataBits[bitIndex]
            bitIndex += 1
          }
        }
      }
      right -= 2
    }

    // Mask selection by penalty score.
    func maskCondition(_ m: Int, _ x: Int, _ y: Int) -> Bool {
      switch m {
      case 0: return (x + y) % 2 == 0
      case 1: return y % 2 == 0
      case 2: return x % 3 == 0
      case 3: return (x + y) % 3 == 0
      case 4: return (x / 3 + y / 2) % 2 == 0
      case 5: return (x * y) % 2 + (x * y) % 3 == 0
      case 6: return ((x * y) % 2 + (x * y) % 3) % 2 == 0
      default: return ((x + y) % 2 + (x * y) % 3) % 2 == 0
      }
    }

    func penaltyScore(_ mask: Int) -> Int {
      var mm = [[Bool]](repeating: [Bool](repeating: false, count: size), count: size)
      for r in 0..<size {
        for c in 0..<size {
          if isFunc[r][c] {
            mm[r][c] = modules[r][c]
          } else {
            mm[r][c] = modules[r][c] != maskCondition(mask, c, r)
          }
        }
      }
      var score = 0
      // N1: runs >= 5 in rows and columns.
      for r in 0..<size {
        var run = 1
        for c in 1..<size {
          if mm[r][c] == mm[r][c - 1] {
            run += 1
          } else {
            if run >= 5 { score += 3 + (run - 5) }
            run = 1
          }
        }
        if run >= 5 { score += 3 + (run - 5) }
      }
      for c in 0..<size {
        var run = 1
        for r in 1..<size {
          if mm[r][c] == mm[r - 1][c] {
            run += 1
          } else {
            if run >= 5 { score += 3 + (run - 5) }
            run = 1
          }
        }
        if run >= 5 { score += 3 + (run - 5) }
      }
      // N2: 2x2 same-colour blocks.
      for r in 0..<(size - 1) {
        for c in 0..<(size - 1) {
          if mm[r][c] && mm[r][c + 1] && mm[r + 1][c] && mm[r + 1][c + 1] {
            score += 3
          } else if !mm[r][c] && !mm[r][c + 1] && !mm[r + 1][c] && !mm[r + 1][c + 1] {
            score += 3
          }
        }
      }
      // N3: finder-like 1:1:3:1:1 patterns (11-module window).
      func finderPatterns(in row: [Bool]) -> Int {
        var count = 0
        let pattern1: [Bool] = [false, false, false, false, true, false, true, true, true, false, true]
        let pattern2: [Bool] = [true, false, true, true, true, false, true, false, false, false, false]
        if row.count >= 11 {
          for c in 0...(row.count - 11) {
            let window = Array(row[c..<(c + 11)])
            if window == pattern1 || window == pattern2 { count += 1 }
          }
        }
        return count
      }
      for r in 0..<size {
        score += finderPatterns(in: mm[r]) * 40
      }
      for c in 0..<size {
        var col = [Bool]()
        col.reserveCapacity(size)
        for r in 0..<size { col.append(mm[r][c]) }
        score += finderPatterns(in: col) * 40
      }
      // N4: dark-module balance (k = floor(|percent*100 - 50| / 5)).
      var dark = 0
      for r in 0..<size {
        for c in 0..<size where mm[r][c] { dark += 1 }
      }
      let total = size * size
      score += (abs(dark * 20 - total * 10) / total) * 10
      return score
    }

    var bestMask = 0
    var bestPenalty = Int.max
    for m in 0..<8 {
      let p = penaltyScore(m)
      if p < bestPenalty {
        bestPenalty = p
        bestMask = m
      }
    }

    // Apply the chosen mask.
    for r in 0..<size {
      for c in 0..<size where !isFunc[r][c] {
        modules[r][c] = modules[r][c] != maskCondition(bestMask, c, r)
      }
    }

    // Write format info (EC level M = 00, LSB-first placement).
    let data5 = bestMask // (0b00 << 3) | mask
    let formatValue = bchFormat(data5)
    let formatBits = (0..<15).map { (formatValue >> $0) & 1 == 1 }
    let copyA: [(Int, Int)] = [(0, 8), (1, 8), (2, 8), (3, 8), (4, 8), (5, 8), (7, 8), (8, 8), (8, 7),
                               (8, 5), (8, 4), (8, 3), (8, 2), (8, 1), (8, 0)]
    for (i, cell) in copyA.enumerated() {
      modules[cell.0][cell.1] = formatBits[i]
    }
    var copyB = [(Int, Int)]()
    for i in 0..<8 { copyB.append((8, size - 1 - i)) }
    for r in (size - 7)..<size { copyB.append((r, 8)) }
    for (i, cell) in copyB.enumerated() {
      modules[cell.0][cell.1] = formatBits[i]
    }
    modules[size - 8][8] = true // dark module

    return modules
  }

  // MARK: Rasterization

  /// Renders the module matrix as a UIImage with a 4-module quiet zone.
  static func render(_ matrix: [[Bool]]) -> UIImage? {
    let size = matrix.count
    let quietZone = 4
    let modulePixels = 4
    let canvas = (size + quietZone * 2) * modulePixels
    let colorSpace = CGColorSpaceCreateDeviceRGB()
    guard let context = CGContext(
      data: nil,
      width: canvas,
      height: canvas,
      bitsPerComponent: 8,
      bytesPerRow: 0,
      space: colorSpace,
      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
    ) else { return nil }

    context.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
    context.fill(CGRect(x: 0, y: 0, width: canvas, height: canvas))
    context.setFillColor(CGColor(red: 0, green: 0, blue: 0, alpha: 1))
    for r in 0..<size {
      for c in 0..<size where matrix[r][c] {
        let rect = CGRect(
          x: (c + quietZone) * modulePixels,
          y: (r + quietZone) * modulePixels,
          width: modulePixels,
          height: modulePixels
        )
        context.fill(rect)
      }
    }
    guard let cgImage = context.makeImage() else { return nil }
    return UIImage(cgImage: cgImage)
  }
}
