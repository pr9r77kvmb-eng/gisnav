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
    @State private var presetsByPalette: [String: [LayerPreset]] = [:]
    /// Group on/off chosen in the layer sheet; a group not in here is as the pack's style ships it.
    @State private var groupOverrides: [String: Bool] = [:]
    @State private var showLayers = false
    @State private var errorText: String?
    @State private var recenter = 0
    @State private var now = Date()
    @State private var arbiter = PositionArbiter()
    @State private var source: PositionSourceKind = .phone
    @State private var showSearch = false
    @State private var focus: MapFocus?
    @State private var mapCenter: CLLocationCoordinate2D?
    @State private var inspectLayersByPalette: [String: [String: String]] = [:]
    @State private var inspected: [Inspect.Item] = []
    @State private var showInspect = false

    private let tick = Timer.publish(every: 1, on: .main, in: .common).autoconnect()

    private var palette: String { night && resolved["night"] != nil ? "night" : "day" }
    private var groups: [LayerGroup] { groupsByPalette[palette] ?? [] }
    private var presets: [LayerPreset] { presetsByPalette[palette] ?? [] }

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
                                hiddenLayerIDs: StyleResolver.hiddenLayerIDs(groups: groups, overrides: groupOverrides),
                                shownLayerIDs: StyleResolver.shownLayerIDs(groups: groups, overrides: groupOverrides),
                                showPhoneLocation: source != .nmea,
                                externalPosition: nmeaCoordinate,
                                recenterRequest: recenter,
                                focus: focus,
                                onCenterChange: { c in DispatchQueue.main.async { mapCenter = c } },
                                inspectLayers: inspectLayersByPalette[palette] ?? [:],
                                onInspect: { found in
                                    let items = Inspect.items(found, sourceLayers: inspectLayersByPalette[palette] ?? [:])
                                    DispatchQueue.main.async { inspected = items; showInspect = !items.isEmpty }
                                },
                                onError: { msg in DispatchQueue.main.async { errorText = msg } })
                    .ignoresSafeArea(edges: .bottom)
            } else if let e = errorText {
                Text(e).foregroundColor(.red).padding()
            } else {
                ProgressView("Preparing style…")
            }
            VStack {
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
                Button { showSearch = true } label: { Label("Find", systemImage: "magnifyingglass") }
                Button { showLayers = true } label: { Label("Layers", systemImage: "square.3.layers.3d") }
                Button { recenter += 1 } label: { Label("Locate", systemImage: "location") }
            }
        }
        .sheet(isPresented: $showLayers) {
            NavigationStack { LayerSheet(groups: groups, presets: presets, overrides: $groupOverrides) }
        }
        .sheet(isPresented: $showSearch) {
            NavigationStack {
                SearchSheet(packDirectory: pack.directory, center: mapCenter) { hit in
                    let e = hit.entry
                    let at = mapCenter != nil && e.bbox != nil ? hit.to : (e.lat, e.lon)
                    focus = MapFocus(id: (focus?.id ?? 0) + 1, latitude: at.0, longitude: at.1,
                                     zoom: NameSearch.zoomFor(e.kindID), bbox: e.bbox, title: e.name)
                    showSearch = false
                }
            }
        }
        .sheet(isPresented: $showInspect) {
            NavigationStack { InspectSheet(items: inspected) }.presentationDetents([.medium, .large])
        }
        .onReceive(tick) { updateSource($0) }
        .onReceive(nmea.$fix) { f in updateSource(Date(), fix: f) }
        .task { prepareStyles() }
    }

    /// Writes styles/<palette>.json with {PACK} replaced into Caches and reads the layer groups.
    private func prepareStyles() {
        var urls: [String: URL] = [:]
        var groupMap: [String: [LayerGroup]] = [:]
        var presetMap: [String: [LayerPreset]] = [:]
        var inspectMap: [String: [String: String]] = [:]
        for style in pack.manifest.styles {
            let out = PackLocations.resolvedStyles
                .appendingPathComponent("\(pack.id)-\(pack.manifest.packVersion)-\(style.palette).json")
            do {
                let data = try StyleResolver.writeResolvedStyle(packDirectory: pack.directory, styleFile: style.file, to: out)
                urls[style.palette] = out
                groupMap[style.palette] = (try? StyleResolver.layerGroups(styleData: data)) ?? []
                presetMap[style.palette] = (try? StyleResolver.presets(styleData: data)) ?? []
                inspectMap[style.palette] = Inspect.sourceLayers(styleData: data)
            } catch {
                errorText = "Style \(style.file): \(error.localizedDescription)"
            }
        }
        if urls["day"] == nil, let first = pack.manifest.styles.first(where: { urls[$0.palette] != nil }) {
            urls["day"] = urls[first.palette]
            groupMap["day"] = groupMap[first.palette]
            presetMap["day"] = presetMap[first.palette]
            inspectMap["day"] = inspectMap[first.palette]
        }
        inspectLayersByPalette = inspectMap
        resolved = urls
        groupsByPalette = groupMap
        presetsByPalette = presetMap
    }
}

struct LayerSheet: View {
    let groups: [LayerGroup]
    let presets: [LayerPreset]
    @Binding var overrides: [String: Bool]
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        List {
            Section(header: Text("Presets"),
                    footer: Text("A preset turns on its layer groups and turns the others off. Toggle groups below to adjust.")) {
                ForEach(presets) { p in
                    Button(p.name) { overrides = StyleResolver.overrides(for: p, groups: groups) }
                }
                Button("Pack default") { overrides = [:] }
            }
            Section(header: Text("Layer groups"), footer: Text("Groups come from gisnav:group in the pack style.")) {
                ForEach(groups) { g in
                    Toggle(isOn: Binding(get: { StyleResolver.isOn(g, overrides: overrides) },
                                         set: { on in overrides[g.name] = on })) {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(g.name)
                            Text("\(g.layerIDs.count) style layers").font(.caption).foregroundColor(.secondary)
                            if StyleResolver.isOn(g, overrides: overrides) {
                                ForEach(g.legend, id: \.self) { item in LegendRow(item: item) }
                            }
                        }
                    }
                }
            }
        }
        .navigationTitle("Layers")
        .toolbar { Button("Done") { dismiss() } }
    }
}

/// One `gisnav:legend` line: a colour swatch and its label, or a text note.
struct LegendRow: View {
    let item: LegendItem

    var body: some View {
        HStack(spacing: 6) {
            if let hex = item.color, let c = StyleResolver.rgb(hex) {
                RoundedRectangle(cornerRadius: 2)
                    .fill(Color(red: c.0, green: c.1, blue: c.2).opacity(0.75))
                    .frame(width: 14, height: 10)
            }
            Text(item.label).font(.caption2).foregroundColor(.secondary)
        }
    }
}

/// Find (owner item O2): the pack's search/names.json, matched on the device by NameSearch (same rules as the web viewer).
struct SearchSheet: View {
    let packDirectory: URL
    let center: CLLocationCoordinate2D?
    let onPick: (NameSearch.Hit) -> Void
    @State private var text = ""
    @State private var index: NameSearch.Index?
    @State private var loaded = false
    @Environment(\.dismiss) private var dismiss

    private var c: (lat: Double, lon: Double)? { center.map { ($0.latitude, $0.longitude) } }
    private var hits: [NameSearch.Hit] { NameSearch.query(index, text, center: c) }

    var body: some View {
        let found = hits
        List {
            if !loaded {
                ProgressView("Loading names…")
            } else if index == nil {
                Text("This pack has no search index.").foregroundColor(.secondary)
            } else if !text.isEmpty && found.isEmpty {
                Text("No match.").foregroundColor(.secondary)
            }
            ForEach(Array(found.enumerated()), id: \.offset) { _, h in
                Button { onPick(h) } label: {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(h.entry.name).foregroundColor(.primary)
                        Text(NameSearch.describe(h, center: c)).font(.caption).foregroundColor(.secondary)
                    }
                }
            }
            if let idx = index, text.isEmpty {
                Text("\(idx.entries.count) names in this pack. Places, peaks, lakes, rivers, bays and channels, "
                     + "islands, parks, trails, campsites, ramps and marinas, markers and lights; no street addresses.")
                    .font(.caption).foregroundColor(.secondary)
            }
        }
        .searchable(text: $text, placement: .navigationBarDrawer(displayMode: .always), prompt: "Name")
        .onSubmit(of: .search) { if let h = hits.first { onPick(h) } }
        .navigationTitle("Find")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar { Button("Done") { dismiss() } }
        .task {
            let dir = packDirectory
            index = await Task.detached(priority: .userInitiated) { NameSearch.loadIndex(packDirectory: dir) }.value
            loaded = true
        }
    }
}

/// Tap-to-inspect (O3): PAD-US areas first in words (owner, manager, access), then every feature's attributes.
struct InspectSheet: View {
    let items: [Inspect.Item]
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        List {
            ForEach(items) { item in
                Section(header: Text(item.title), footer: item.summary.isEmpty ? Text(item.layerID) : nil) {
                    ForEach(Array((item.summary.isEmpty ? item.rows : item.summary).enumerated()), id: \.offset) { _, r in
                        HStack(alignment: .top) {
                            Text(r.0).font(.caption).foregroundColor(.secondary).frame(width: 110, alignment: .leading)
                            Text(r.1).font(.caption).textSelection(.enabled)
                        }
                    }
                }
            }
        }
        .navigationTitle("Here")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar { Button("Done") { dismiss() } }
    }
}
