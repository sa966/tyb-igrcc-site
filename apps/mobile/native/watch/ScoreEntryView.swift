import SwiftUI
import WatchKit

/// Premium hole-by-hole stroke entry. Everything lives on a single screen so
/// the previous/next hole controls are always visible: a compact round header,
/// a gold-accented stroke card (Digital Crown or −/+), tappable player chips
/// (swipe-free, works for up to 4 players), and a persistent Back/Next row.
///
/// Every stroke change is pushed to the phone immediately; every hole change is
/// reported back so the phone follows along in realtime.
struct ScoreEntryView: View {
  @EnvironmentObject private var store: ScoreStore

  /// Hole index a birdie/eagle badge has already fired for — stops a Digital
  /// Crown scrub from re-triggering the haptic every tick while it sits on a
  /// good score, without needing to reset anything when the hole changes
  /// (a fresh hole number just never matches).
  @State private var celebratedHole: Int?
  @State private var celebrationLabel: String?

  private var strokeBinding: Binding<Double> {
    Binding(
      get: { Double(store.currentStrokes) },
      set: { newValue in
        let strokes = Int(newValue.rounded())
        store.currentStrokes = strokes
        save(strokes)
      }
    )
  }

  var body: some View {
    // A ScrollView wrapper so the full card fits on smaller watch sizes (or
    // whenever a 4-player strip pushes the nav row past the screen) without
    // clipping anything — the crown still drives strokes exactly as before
    // since digitalCrownRotation is attached to the ScrollView itself, the
    // idiomatic way to combine crown input with swipe-scrollable content.
    ScrollView {
      VStack(spacing: 5) {
        roundHeader
        scoreCard
        playerStrip
        navigationRow
        syncStatusRow
      }
      .padding(.horizontal, 10)
      .padding(.vertical, 6)
    }
    .digitalCrownRotation(
      strokeBinding,
      from: 1,
      through: 12,
      by: 1,
      sensitivity: .low,
      isContinuous: false
    )
  }

  private var roundHeader: some View {
    VStack(spacing: 1) {
      HStack(spacing: 4) {
        Text((store.config?.name ?? "").uppercased())
          .font(.system(size: 8, weight: .bold, design: .rounded))
          .tracking(0.8)
          .foregroundColor(.tybGold)
          .lineLimit(1)
          .minimumScaleFactor(0.6)
        Spacer()
        Button {
          store.exitToMenu()
        } label: {
          Image(systemName: "house.fill")
            .font(.system(size: 9, weight: .bold))
            .foregroundColor(.white.opacity(0.7))
        }
        .buttonStyle(.plain)
      }
      HStack(spacing: 6) {
        Text("HOLE \(store.config?.currentHoleIndex ?? 1) / \(store.config?.holes.count ?? 18)")
          .font(.system(size: 14, weight: .heavy, design: .rounded))
          .foregroundColor(.white)
          .monospacedDigit()
        Spacer()
        if let meta = store.currentHoleMeta, let par = meta.par {
          Text("PAR \(par)")
            .font(.system(size: 10, weight: .heavy, design: .rounded))
            .foregroundColor(.tybGold)
            .padding(.horizontal, 8)
            .padding(.vertical, 3)
            .background(Capsule().fill(Color.white.opacity(0.10)))
        }
      }
    }
  }

  /// Strokes are capped at 12 by the Digital Crown binding; the ring reads
  /// that same 1–12 scale so the fill always matches what the crown can reach.
  private static let maxStrokesOnRing = 12

  private var scoreCard: some View {
    VStack(spacing: 4) {
      Text(store.currentPlayer?.name ?? "—")
        .font(.system(size: 11, weight: .semibold))
        .foregroundColor(.white.opacity(0.85))
        .lineLimit(1)
      ZStack {
        Circle()
          .stroke(Color.white.opacity(0.14), lineWidth: 4)
        Circle()
          .trim(from: 0, to: CGFloat(store.currentStrokes) / CGFloat(Self.maxStrokesOnRing))
          .stroke(Color.tybGold, style: StrokeStyle(lineWidth: 4, lineCap: .round))
          .rotationEffect(.degrees(-90))
          .animation(.snappy(duration: 0.25), value: store.currentStrokes)
        Text("\(store.currentStrokes)")
          .font(.system(size: 42, weight: .black, design: .rounded))
          .foregroundColor(.white)
          .monospacedDigit()
          .contentTransition(.numericText())
          .animation(.snappy(duration: 0.2), value: store.currentStrokes)
        if let celebrationLabel {
          Text(celebrationLabel)
            .font(.system(size: 10, weight: .heavy, design: .rounded))
            .tracking(0.8)
            .foregroundColor(.fairwayDeep)
            .padding(.horizontal, 8)
            .padding(.vertical, 3)
            .background(Capsule().fill(Color.tybGold))
            .offset(y: -50)
            .transition(.opacity.combined(with: .scale(scale: 0.7)))
        }
      }
      .frame(width: 78, height: 78)
      HStack(spacing: 16) {
        stepperButton(systemImage: "minus", prominent: false) { adjustStrokes(by: -1) }
          .disabled(store.currentStrokes <= 1)
          .opacity(store.currentStrokes <= 1 ? 0.35 : 1)
        stepperButton(systemImage: "plus", prominent: true) { adjustStrokes(by: 1) }
      }
    }
    .frame(maxWidth: .infinity)
    .padding(.vertical, 6)
    .background(RoundedRectangle(cornerRadius: 18).fill(Color.white.opacity(0.07)))
    .overlay(RoundedRectangle(cornerRadius: 18).stroke(Color.white.opacity(0.12), lineWidth: 1))
  }

  private func stepperButton(systemImage: String, prominent: Bool, action: @escaping () -> Void) -> some View {
    Button(action: action) {
      Image(systemName: systemImage)
        .font(.system(size: 16, weight: .bold))
        .foregroundColor(prominent ? .fairwayDeep : .white)
        .frame(width: 38, height: 30)
        .background(Capsule().fill(prominent ? Color.tybGold : Color.white.opacity(0.14)))
    }
    .buttonStyle(.plain)
  }

  private var playerStrip: some View {
    let players = store.config?.players ?? []
    return HStack(spacing: 8) {
      ForEach(players) { player in
        playerChip(player)
      }
    }
  }

  private func playerChip(_ player: WatchPlayer) -> some View {
    let active = player.golferId == store.currentPlayerId
    return Button {
      store.setCurrentPlayer(player)
    } label: {
      VStack(spacing: 1) {
        Text(player.initials)
          .font(.system(size: active ? 14 : 12, weight: .heavy, design: .rounded))
          .foregroundColor(active ? .fairwayDeep : .white)
          .frame(width: 28, height: 28)
          .background(Circle().fill(active ? Color.tybGold : Color.white.opacity(0.14)))
          .overlay(Circle().stroke(active ? Color.white.opacity(0.7) : Color.clear, lineWidth: 1.5))
        Text(player.firstName)
          .font(.system(size: 7, weight: active ? .bold : .regular))
          .foregroundColor(active ? .white : .white.opacity(0.55))
          .lineLimit(1)
          .minimumScaleFactor(0.6)
      }
    }
    .buttonStyle(.plain)
  }

  private var navigationRow: some View {
    let atFirst = (store.config?.currentHoleIndex ?? 1) <= 1
    return HStack(spacing: 8) {
      Button {
        moveHole(-1)
      } label: {
        HStack(spacing: 3) {
          Image(systemName: "chevron.left")
          Text("Back")
        }
        .font(.system(size: 11, weight: .bold))
        .foregroundColor(.white)
        .frame(maxWidth: .infinity)
        .frame(height: 30)
        .background(Capsule().fill(Color.white.opacity(0.12)))
      }
      .buttonStyle(.plain)
      .disabled(atFirst)
      .opacity(atFirst ? 0.35 : 1)

      Button {
        moveHole(1)
      } label: {
        HStack(spacing: 3) {
          Text("Next")
          Image(systemName: "chevron.right")
        }
        .font(.system(size: 11, weight: .bold))
        .foregroundColor(.fairwayDeep)
        .frame(maxWidth: .infinity)
        .frame(height: 30)
        .background(Capsule().fill(Color.tybGold))
      }
      .buttonStyle(.plain)
    }
  }

  private var syncStatusRow: some View {
    HStack(spacing: 4) {
      Circle()
        .fill(store.syncStatus == .synced ? Color.green : store.syncStatus == .offline ? Color.red : Color.orange)
        .frame(width: 6, height: 6)
      Text(statusText)
        .font(.system(size: 9))
        .foregroundColor(.white.opacity(0.6))
    }
  }

  private var statusText: String {
    switch store.syncStatus {
    case .synced: return store.pendingCount == 0 ? "Synced" : "\(store.pendingCount) queued"
    case .queued: return "\(store.pendingCount) queued"
    case .offline: return "Phone offline"
    }
  }

  private func adjustStrokes(by delta: Int) {
    let next = min(max(store.currentStrokes + delta, 1), 12)
    save(next)
  }

  private func save(_ strokes: Int) {
    guard let config = store.config, let player = store.currentPlayer else { return }
    let clamped = min(max(strokes, 1), 12)
    store.commit(strokes: clamped)
    LocationService.shared.markActivity()
    WatchConnectivityManager.shared.sendScore(
      roundId: config.roundId,
      playerId: player.golferId,
      hole: config.currentHoleIndex,
      strokes: clamped
    )
    maybeCelebrate(strokes: clamped, hole: config.currentHoleIndex)
  }

  /// A small haptic-and-badge moment the instant a stroke lands under par —
  /// the one bit of delight that only really makes sense on a device you're
  /// already wearing mid-swing, not a screen you check after the round.
  /// Fires once per hole (re-adjusting the same hole back onto a good score
  /// doesn't spam it) and never blocks or delays the actual score sync above.
  private func maybeCelebrate(strokes: Int, hole: Int) {
    guard let par = store.currentHoleMeta?.par, strokes < par, celebratedHole != hole else { return }
    celebratedHole = hole
    let underBy = par - strokes
    WKInterfaceDevice.current().play(underBy >= 2 ? .success : .click)
    withAnimation(.snappy(duration: 0.25)) {
      celebrationLabel = underBy >= 2 ? "EAGLE" : "BIRDIE"
    }
    DispatchQueue.main.asyncAfter(deadline: .now() + 1.4) {
      withAnimation(.easeIn(duration: 0.3)) {
        celebrationLabel = nil
      }
    }
  }

  private func moveHole(_ delta: Int) {
    guard let config = store.config else { return }
    if delta < 0 {
      store.moveToPreviousHole()
    } else {
      store.moveToNextHole()
    }
    let playerId = store.currentPlayerId ?? config.players.first?.golferId ?? ""
    WatchConnectivityManager.shared.sendHoleEntered(
      roundId: config.roundId,
      playerId: playerId,
      holeNumber: store.config?.currentHoleIndex ?? config.currentHoleIndex
    )
  }
}

private extension WatchPlayer {
  var initials: String {
    let parts = name.split(separator: " ").map(String.init)
    let first = parts.first?.prefix(1) ?? ""
    let last = parts.count > 1 ? (parts.last?.prefix(1) ?? "") : ""
    return (first + last).uppercased()
  }

  var firstName: String {
    name.split(separator: " ").first.map(String.init) ?? name
  }
}
