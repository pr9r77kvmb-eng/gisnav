import Foundation
import Network

enum NMEATransport: String, CaseIterable, Identifiable, Codable {
    case tcp, udp
    var id: String { rawValue }
    var label: String { self == .tcp ? "TCP (connect to gateway)" : "UDP (listen, unicast only)" }
}

/// App settings stored in UserDefaults.
final class AppSettings: ObservableObject {
    private let d = UserDefaults.standard

    @Published var serverURL: String { didSet { d.set(serverURL, forKey: "serverURL") } }
    @Published var nmeaEnabled: Bool { didSet { d.set(nmeaEnabled, forKey: "nmea.enabled") } }
    @Published var nmeaHost: String { didSet { d.set(nmeaHost, forKey: "nmea.host") } }
    @Published var nmeaPort: Int { didSet { d.set(nmeaPort, forKey: "nmea.port") } }
    @Published var nmeaTransport: NMEATransport { didSet { d.set(nmeaTransport.rawValue, forKey: "nmea.transport") } }

    static let defaultNMEAPort = 10110

    init() {
        serverURL = d.string(forKey: "serverURL") ?? "https://192.168.1.10:8443"
        nmeaEnabled = d.bool(forKey: "nmea.enabled")
        nmeaHost = d.string(forKey: "nmea.host") ?? "192.168.4.1"
        let p = d.integer(forKey: "nmea.port")
        nmeaPort = (1...65535).contains(p) ? p : Self.defaultNMEAPort
        nmeaTransport = NMEATransport(rawValue: d.string(forKey: "nmea.transport") ?? "") ?? .tcp
    }
}

/// Reads NMEA 0183 over Wi-Fi with Network.framework.
/// - TCP: connects to host:port (most gateways serve 10110/TCP). Recommended.
/// - UDP: listens on the port for unicast datagrams sent to this iPhone. Receiving UDP *broadcast* or
///   multicast needs Apple's restricted multicast entitlement (TN3179), which a free Apple ID cannot get.
/// Published values are updated on the main thread.
final class NMEAService: ObservableObject {
    @Published private(set) var fix = NMEAFixState()
    @Published private(set) var status = "Off"

    private let queue = DispatchQueue(label: "gisnav.nmea")
    private var connection: NWConnection?
    private var listener: NWListener?
    private var udpConnections: [NWConnection] = []
    private var buffer = NMEALineBuffer()      // queue only
    private var queueFix = NMEAFixState()      // queue only
    private var running = false                // queue only
    private var config: (host: String, port: UInt16, transport: NMEATransport)?

    /// (Re)starts with the given settings, or stops when disabled.
    func apply(enabled: Bool, host: String, port: Int, transport: NMEATransport) {
        queue.async {
            self.stopOnQueue()
            guard enabled, let p = UInt16(exactly: port), p > 0 else {
                self.publish(status: "Off")
                return
            }
            self.config = (host.trimmingCharacters(in: .whitespaces), p, transport)
            self.running = true
            self.startOnQueue()
        }
    }

    func stop() { queue.async { self.stopOnQueue(); self.publish(status: "Off") } }

    // MARK: queue-confined

    private func startOnQueue() {
        guard running, let cfg = config, let port = NWEndpoint.Port(rawValue: cfg.port) else { return }
        switch cfg.transport {
        case .tcp:
            guard !cfg.host.isEmpty else { publish(status: "No host set"); return }
            let c = NWConnection(host: NWEndpoint.Host(cfg.host), port: port, using: .tcp)
            connection = c
            c.stateUpdateHandler = { [weak self] state in self?.tcpStateChanged(state, c) }
            publish(status: "Connecting to \(cfg.host):\(cfg.port)…")
            c.start(queue: queue)
        case .udp:
            do {
                let l = try NWListener(using: .udp, on: port)
                listener = l
                l.newConnectionHandler = { [weak self] conn in self?.acceptUDP(conn) }
                l.stateUpdateHandler = { [weak self] state in
                    // Ignore callbacks from a listener that was already replaced or cancelled.
                    guard let self, l === self.listener else { return }
                    switch state {
                    case .ready: self.publish(status: "Listening on UDP \(cfg.port)")
                    case .failed(let e): self.publish(status: "UDP failed: \(e)"); self.retryLater()
                    default: break
                    }
                }
                l.start(queue: queue)
            } catch {
                publish(status: "UDP listen failed: \(error)")
                retryLater()
            }
        }
    }

    private func tcpStateChanged(_ state: NWConnection.State, _ c: NWConnection) {
        guard c === connection else { return } // stale callback from a cancelled connection
        switch state {
        case .ready:
            publish(status: "Connected (TCP)")
            receiveTCP(c)
        case .waiting(let e):
            if case .localNetworkDenied? = c.currentPath?.unsatisfiedReason {
                publish(status: "Local Network access denied (Settings > Privacy & Security > Local Network)")
            } else {
                publish(status: "Waiting: \(e)")
            }
        case .failed(let e):
            publish(status: "TCP failed: \(e)")
            retryLater()
        default:
            break
        }
    }

    private func receiveTCP(_ c: NWConnection) {
        c.receive(minimumIncompleteLength: 1, maximumLength: 65536) { [weak self] data, _, isComplete, error in
            guard let self, c === self.connection else { return } // connection was replaced or cancelled
            if let data, !data.isEmpty { self.consume(data) }
            if isComplete || error != nil {
                self.publish(status: "Disconnected")
                self.retryLater()
                return
            }
            self.receiveTCP(c)
        }
    }

    private func acceptUDP(_ conn: NWConnection) {
        udpConnections.append(conn)
        if udpConnections.count > 8 { udpConnections.removeFirst().cancel() }
        conn.start(queue: queue)
        receiveUDP(conn)
    }

    private func receiveUDP(_ conn: NWConnection) {
        conn.receiveMessage { [weak self] data, _, _, error in
            guard let self, self.udpConnections.contains(where: { $0 === conn }) else { return }
            if let data, !data.isEmpty {
                // A datagram may hold several sentences and may lack the final newline.
                var d = data
                if d.last != 0x0A { d.append(0x0A) }
                self.consume(d)
            }
            if error == nil { self.receiveUDP(conn) }
        }
    }

    private func consume(_ data: Data) {
        let now = Date()
        for line in buffer.append(data) { queueFix.ingest(line: line, at: now) }
        let snapshot = queueFix
        DispatchQueue.main.async { self.fix = snapshot }
    }

    private func retryLater() {
        stopTransportOnly()
        queue.asyncAfter(deadline: .now() + 3) { [weak self] in
            guard let self, self.running, self.connection == nil, self.listener == nil else { return }
            self.startOnQueue()
        }
    }

    private func stopTransportOnly() {
        connection?.cancel(); connection = nil
        listener?.cancel(); listener = nil
        udpConnections.forEach { $0.cancel() }; udpConnections.removeAll()
        buffer = NMEALineBuffer()
    }

    private func stopOnQueue() {
        running = false
        stopTransportOnly()
    }

    private func publish(status s: String) {
        DispatchQueue.main.async { self.status = s }
    }
}

extension NMEAService: AISTargetSource {
    var aisSentenceCount: Int { fix.aisSentences }
}
