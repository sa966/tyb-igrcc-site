import SwiftUI

/// End-of-round summary. Sends the totals to the phone (which owns the real
/// backend record), then resets to idle.
struct SummaryView: View {
  @EnvironmentObject private var store: ScoreStore

  var body: some View {
    ScrollView {
      VStack(spacing: 12) {
        if let summary = store.summary {
          VStack(spacing: 4) {
            Text("\(summary.totalStrokes)")
              .font(.system(size: 48, weight: .bold, design: .rounded))
              .monospacedDigit()
              .foregroundColor(.white)
            Text("TOTAL STROKES")
              .font(.system(size: 9, weight: .bold, design: .rounded))
              .tracking(1)
              .foregroundColor(.tybGold)
          }
          .padding(.top, 12)

          if summary.toPar >= 0 {
            Text("+\(summary.toPar)")
              .font(.title2.weight(.semibold))
              .foregroundColor(summary.toPar > 0 ? .orange : .green)
          } else {
            Text("\(summary.toPar)")
              .font(.title2.weight(.semibold))
              .foregroundColor(.green)
          }

          Text("\(summary.holes) holes")
            .font(.caption)
            .foregroundColor(.white.opacity(0.7))

          Button {
            WatchConnectivityManager.shared.sendRoundSummary(summary)
            store.reset()
          } label: {
            Text("Finish round")
              .font(.headline)
              .foregroundColor(.fairwayDeep)
              .frame(maxWidth: .infinity)
          }
          .buttonStyle(.borderedProminent)
          .tint(.tybGold)
        }
      }
      .padding()
    }
  }
}
