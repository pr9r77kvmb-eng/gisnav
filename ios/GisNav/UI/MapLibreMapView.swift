import CoreLocation
import MapLibre
import SwiftUI
import UIKit

/// SwiftUI wrapper around MLNMapView (MapLibre Native iOS 7.1.0).
/// The style is a local file (pack style with {PACK} replaced by the pack's file:// URL); its sources are
/// pmtiles://file:///... archives, file:// glyphs and file:// sprites, so the map works with no network.
struct MapLibreMapView: UIViewRepresentable {
    var styleURL: URL
    /// Region bbox [W, S, E, N], fitted once when the first style has loaded.
    var initialBounds: [Double]
    /// Layers hidden by the layer sheet (on top of the style's own visibility).
    var hiddenLayerIDs: Set<String>
    /// Layers of groups turned on in the layer sheet, shown even where the style ships them hidden.
    var shownLayerIDs: Set<String> = []
    /// Phone GPS dot (MapLibre's user location) on or off.
    var showPhoneLocation: Bool
    /// NMEA position drawn as our own dot when NMEA is the active source.
    var externalPosition: CLLocationCoordinate2D?
    /// Incremented by the "locate" button.
    var recenterRequest: Int
    var onError: (String) -> Void = { _ in }

    static let externalSourceID = "gisnav-nmea-position"

    func makeCoordinator() -> Coordinator { Coordinator(parent: self) }

    func makeUIView(context: Context) -> MLNMapView {
        let map = MLNMapView(frame: .zero, styleURL: styleURL)
        map.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        map.delegate = context.coordinator
        map.showsScale = true
        map.showsUserLocation = showPhoneLocation
        context.coordinator.loadedStyleURL = styleURL
        context.coordinator.handledRecenter = recenterRequest
        return map
    }

    func updateUIView(_ map: MLNMapView, context: Context) {
        let c = context.coordinator
        c.parent = self
        if c.loadedStyleURL != styleURL {
            c.loadedStyleURL = styleURL
            c.originalVisibility = [:]
            map.styleURL = styleURL // day/night switch; camera is kept
        }
        if map.showsUserLocation != showPhoneLocation {
            map.showsUserLocation = showPhoneLocation
        }
        if let style = map.style {
            c.applyVisibility(style)
            c.applyExternalPosition(style)
        }
        if c.handledRecenter != recenterRequest {
            c.handledRecenter = recenterRequest
            if let p = externalPosition {
                map.setCenter(p, animated: true)
            } else if showPhoneLocation {
                map.userTrackingMode = .follow
            }
        }
    }

    final class Coordinator: NSObject, MLNMapViewDelegate {
        var parent: MapLibreMapView
        var loadedStyleURL: URL?
        var handledRecenter = 0
        var didFitBounds = false
        /// Visibility each layer had in the style JSON, so a layer the style hides stays hidden.
        var originalVisibility: [String: Bool] = [:]

        init(parent: MapLibreMapView) { self.parent = parent }

        func mapView(_ mapView: MLNMapView, didFinishLoading style: MLNStyle) {
            originalVisibility = [:]
            for layer in style.layers {
                originalVisibility[layer.identifier] = layer.isVisible
            }
            installExternalLayers(style)
            applyVisibility(style)
            applyExternalPosition(style)
            if !didFitBounds {
                didFitBounds = true
                let b = parent.initialBounds
                if b.count == 4, b[0] < b[2], b[1] < b[3] {
                    let bounds = MLNCoordinateBounds(sw: CLLocationCoordinate2D(latitude: b[1], longitude: b[0]),
                                                     ne: CLLocationCoordinate2D(latitude: b[3], longitude: b[2]))
                    mapView.setVisibleCoordinateBounds(bounds, animated: false)
                }
            }
        }

        func mapViewDidFailLoadingMap(_ mapView: MLNMapView, withError error: Error) {
            parent.onError("Map failed to load: \(error.localizedDescription)")
        }

        func applyVisibility(_ style: MLNStyle) {
            for layer in style.layers {
                let id = layer.identifier
                guard let original = originalVisibility[id] else { continue } // our own layers
                let visible = !parent.hiddenLayerIDs.contains(id) && (original || parent.shownLayerIDs.contains(id))
                if layer.isVisible != visible { layer.isVisible = visible }
            }
        }

        func installExternalLayers(_ style: MLNStyle) {
            let id = MapLibreMapView.externalSourceID
            guard style.source(withIdentifier: id) == nil else { return }
            let source = MLNShapeSource(identifier: id, shape: nil, options: nil)
            style.addSource(source)

            let halo = MLNCircleStyleLayer(identifier: id + "-halo", source: source)
            halo.circleRadius = NSExpression(forConstantValue: 16)
            halo.circleColor = NSExpression(forConstantValue: UIColor.systemOrange)
            halo.circleOpacity = NSExpression(forConstantValue: 0.25)
            style.addLayer(halo)

            let dot = MLNCircleStyleLayer(identifier: id + "-dot", source: source)
            dot.circleRadius = NSExpression(forConstantValue: 7)
            dot.circleColor = NSExpression(forConstantValue: UIColor.systemOrange)
            dot.circleStrokeColor = NSExpression(forConstantValue: UIColor.white)
            dot.circleStrokeWidth = NSExpression(forConstantValue: 2)
            style.addLayer(dot)
        }

        func applyExternalPosition(_ style: MLNStyle) {
            guard let source = style.source(withIdentifier: MapLibreMapView.externalSourceID) as? MLNShapeSource else { return }
            if let p = parent.externalPosition {
                let f = MLNPointFeature()
                f.coordinate = p
                source.shape = f
            } else {
                source.shape = nil
            }
        }
    }
}
