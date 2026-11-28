import Combine
import CoreLocation
import SwiftUI

struct MapScreen: View {
    let pack: InstalledPack
    @EnvironmentObject private var settings: AppSettings
    @EnvironmentObject private var nmea: NMEAService

    @State private var night = false
    @State private var resolved: [String: URL] = [:]        // palette -> resolved style file
    @State private var groupsByPalette: [String: [LayerGroup]] = [:]
    @State private var hiddenGroups: Set<String> = []
    @State private var showLayers = false
    @State private var errorText: String?
    @State private var recenter = 0
    @State private var now = Date()
    @State private var arbiter = PositionArbiter()
    @State private var source: PositionSourceKind = .phone

    private let tick = Timer.publish(every: 1, on: .main, in: .common).autoconnect()

    private var palette: String { night && resolved["night"] != nil ? "night" : "day" }
    private var groups: [LayerGroup] { groupsByPalette[palette] ?? [] }

    /// `fix` is passed in because @Published emits before the property changes.
    private func updateSource(_ t: Date, fix: NMEAFixState? = nil) {
        now = t
        source = arbiter.update(nmeaEnabled: settings.nmeaEnabled, fix: fix ?? nmea.fix, now: t)
    }
    private var nmeaCoordinate: CLLocationCoordinate2D? {
        guard source == .nmea, let lat = nmea.fix.latitude, let lon = nmea.fix.longitude else { return nil }
        return CLLocationCoordinate2D(latitude: lat, longitude: lon)
    }

    var body: some View {
        ZStack {
            if let url = resolved[palette] {
                MapLibreMapView(styleURL: url,
                                initialBounds: pack.manifest.region.bbox,
                                hiddenLayerIDs: StyleResolver.hiddenLayerIDs(groups: groups, hiddenGroups: hiddenGroups),
                                showPhoneLocation: source != .nmea,
                                externalPosition: nmeaCoordinate,
                                recenterRequest: recenter,
                                onError: { msg in DispatchQueue.main.async { errorText = msg } })
                    .ignoresSafeArea(edges: .bottom)
            } else if let e = errorText {
                Text(e).foregroundColor(.red).padding()
            } else {
                ProgressView("Preparing style…")
            }
            VStack {
                NotForNavigationBanner().padding(.top, 6)
                Spacer()
                VStack(spacing: 2) {
                    Text(source.label).font(.caption.weight(.semibold))
                    if source == .phoneFallback, let age = nmea.fix.age(at: now) {
                        Text("Last NMEA fix \(Int(age)) s ago").font(.caption2).foregroundColor(.secondary)
                    }
                    if source == .nmea, let sog = nmea.fix.speedKnots {
                        let cog = nmea.fix.courseTrue.map { String(format: "%03.0f°", $0) } ?? "–"
                        Text("SOG \(String(format: "%.1f", sog)) kn  COG \(cog)")
                            .font(.caption2.monospacedDigit())
                    }
                    if let e = errorText, resolved[palette] != nil {
                        Text(e).font(.caption2).foregroundColor(.red)
                    }
                }
                .padding(.horizontal, 10).padding(.vertical, 5)
                .background(.ultraThinMaterial)
                .clipShape(RoundedRectangle(cornerRadius: 8))
                .padding(.bottom, 24)
                .allowsHitTesting(false)
            }
        }
        .navigationTitle(pack.manifest.region.name)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItemGroup(placement: .navigationBarTrailing) {
                Button { night.toggle() } label: {
                    Label(night ? "Day" : "Night", systemImage: night ? "sun.max" : "moon")
                }
                .disabled(resolved["night"] == nil)
                Button { showLayers = true } label: { Label("Layers", systemImage: "square.3.layers.3d") }
                Button { recenter += 1 } label: { Label("Locate", systemImage: "location") }
            }
        }
        .sheet(isPresented: $showLayers) {
            NavigationStack { LayerSheet(groups: groups, hiddenGroups: $hiddenGroups) }
        }
        .onReceive(tick) { updateSource($0) }
        .onReceive(nmea.$fix) { f in updateSource(Date(), fix: f) }
        .task { prepareStyles() }
    }

    /// Writes styles/<palette>.json with {PACK} replaced into Caches and reads the layer groups.
    private func prepareStyles() {
        var urls: [String: URL] = [:]
        var groupMap: [String: [LayerGroup]] = [:]
        for style in pack.manifest.styles {
            let out = PackLocations.resolvedStyles
                .appendingPathComponent("\(pack.id)-\(pack.manifest.packVersion)-\(style.palette).json")
            do {
                let data = try StyleResolver.writeResolvedStyle(packDirectory: pack.directory, styleFile: style.file, to: out)
                urls[style.palette] = out
                groupMap[style.palette] = (try? StyleResolver.layerGroups(styleData: data)) ?? []
            } catch {
                errorText = "Style \(style.file): \(error.localizedDescription)"
            }
        }
        if urls["day"] == nil, let first = pack.manifest.styles.first(where: { urls[$0.palette] != nil }) {
            urls["day"] = urls[first.palette]
            groupMap["day"] = groupMap[first.palette]
        }
        resolved = urls
        groupsByPalette = groupMap
    }
}

struct LayerSheet: View {
    let groups: [LayerGroup]
    @Binding var hiddenGroups: Set<String>
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        List {
            Section(footer: Text("Groups come from gisnav:group in the pack style. Not for navigation.")) {
                ForEach(groups) { g in
                    Toggle(isOn: Binding(get: { !hiddenGroups.contains(g.name) },
                                         set: { on in
                                             if on { hiddenGroups.remove(g.name) } else { hiddenGroups.insert(g.name) }
                                         })) {
                        VStack(alignment: .leading) {
                            Text(g.name)
                            Text("\(g.layerIDs.count) style layers").font(.caption).foregroundColor(.secondary)
                        }
                    }
                }
            }
        }
        .navigationTitle("Layers")
        .toolbar { Button("Done") { dismiss() } }
    }
}
