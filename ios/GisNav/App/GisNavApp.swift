import SwiftUI

@main
struct GisNavApp: App {
    @StateObject private var store = PackStore()
    @StateObject private var settings = AppSettings()
    @StateObject private var nmea = NMEAService()

    var body: some Scene {
        WindowGroup {
            NavigationStack {
                PackListView()
            }
            .environmentObject(store)
            .environmentObject(settings)
            .environmentObject(nmea)
            .onOpenURL { url in
                // A .zip or folder opened from the Files app ("Open in GisNav" / share sheet).
                store.importPack(from: url)
            }
            .onAppear { applyNMEA() }
            .onChange(of: settings.nmeaEnabled) { _ in applyNMEA() }
            .onChange(of: settings.nmeaHost) { _ in applyNMEA() }
            .onChange(of: settings.nmeaPort) { _ in applyNMEA() }
            .onChange(of: settings.nmeaTransport) { _ in applyNMEA() }
        }
    }

    private func applyNMEA() {
        nmea.apply(enabled: settings.nmeaEnabled, host: settings.nmeaHost,
                   port: settings.nmeaPort, transport: settings.nmeaTransport)
    }
}

/// Permanent label on every chart view (CLAUDE.md hard rule).
struct NotForNavigationBanner: View {
    var body: some View {
        Text("Not for navigation · planning only")
            .font(.caption.weight(.bold))
            .foregroundColor(.white)
            .padding(.horizontal, 10)
            .padding(.vertical, 4)
            .background(Color.red.opacity(0.85))
            .clipShape(Capsule())
            .accessibilityLabel("Not for navigation. Planning only.")
            .allowsHitTesting(false)
    }
}
