import Foundation
import Security

/// How the app decides to trust the laptop's HTTPS server (mkcert certificate). In order:
/// 1. System trust: the mkcert root CA profile is installed and switched on in
///    Settings > General > About > Certificate Trust Settings (the same step Safari needs).
/// 2. A root CA the user imported into the app (rootCA.pem from `mkcert -CAROOT`), used as the only anchor.
///    Normal chain, expiry and host-name checks still apply.
/// 3. An exception the user approved for one host:port after comparing the certificate's SHA-256
///    fingerprint with the one printed on the laptop. Only that exact certificate is accepted.
/// Anything else is rejected. TLS validation is never switched off globally.
enum TrustDecision: Equatable {
    case systemTrusted
    case pinnedCA
    case approvedException
    case rejected(leafSHA256: String?, summary: String?)
}

enum CertificateParsing {
    /// DER blocks from PEM text (one or more BEGIN CERTIFICATE blocks) or a single DER certificate.
    static func derBlocks(from data: Data) -> [Data] {
        if let text = String(data: data, encoding: .utf8), text.contains("-----BEGIN CERTIFICATE-----") {
            var out: [Data] = []
            var current: String?
            for rawLine in text.components(separatedBy: .newlines) {
                let line = rawLine.trimmingCharacters(in: .whitespaces)
                if line == "-----BEGIN CERTIFICATE-----" {
                    current = ""
                } else if line == "-----END CERTIFICATE-----" {
                    if let b64 = current, let der = Data(base64Encoded: b64) { out.append(der) }
                    current = nil
                } else if current != nil {
                    current! += line
                }
            }
            return out
        }
        return data.isEmpty ? [] : [data]
    }

    static func fingerprint(of certificate: SecCertificate) -> String {
        FileHasher.sha256Hex(of: SecCertificateCopyData(certificate) as Data)
    }

    /// "AB:CD:..." for display, so the user can compare with the laptop output.
    static func colonHex(_ hex: String) -> String {
        var parts: [String] = []
        var i = hex.startIndex
        while i < hex.endIndex {
            let j = hex.index(i, offsetBy: 2, limitedBy: hex.endIndex) ?? hex.endIndex
            parts.append(String(hex[i..<j]).uppercased())
            i = j
        }
        return parts.joined(separator: ":")
    }
}

final class TrustStore {
    static let shared = TrustStore()

    private let directory: URL
    private let defaults: UserDefaults
    private let exceptionsKey = "trust.approvedLeafSHA256"

    init(directory: URL? = nil, defaults: UserDefaults = .standard) {
        self.directory = directory ?? FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("trust", isDirectory: true)
        self.defaults = defaults
        try? FileManager.default.createDirectory(at: self.directory, withIntermediateDirectories: true)
    }

    // MARK: Imported root CAs

    /// Stores every certificate found in the file; returns their fingerprints.
    @discardableResult
    func importCACertificates(from data: Data) throws -> [String] {
        let blocks = CertificateParsing.derBlocks(from: data)
        var fps: [String] = []
        for der in blocks {
            guard let cert = SecCertificateCreateWithData(nil, der as CFData) else { continue }
            let fp = CertificateParsing.fingerprint(of: cert)
            try der.write(to: directory.appendingPathComponent("ca-\(fp).der"), options: .atomic)
            fps.append(fp)
        }
        if fps.isEmpty { throw CocoaError(.fileReadCorruptFile) }
        return fps
    }

    func pinnedCACertificates() -> [SecCertificate] {
        let files = (try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)) ?? []
        return files.filter { $0.lastPathComponent.hasPrefix("ca-") && $0.pathExtension == "der" }
            .compactMap { try? Data(contentsOf: $0) }
            .compactMap { SecCertificateCreateWithData(nil, $0 as CFData) }
    }

    func pinnedCASummaries() -> [String] {
        pinnedCACertificates().map { cert in
            let name = (SecCertificateCopySubjectSummary(cert) as String?) ?? "certificate"
            return "\(name) (\(CertificateParsing.fingerprint(of: cert).prefix(16))…)"
        }
    }

    func removeAllCACertificates() {
        let files = (try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)) ?? []
        for f in files where f.lastPathComponent.hasPrefix("ca-") { try? FileManager.default.removeItem(at: f) }
    }

    // MARK: Per-host exceptions (exact leaf certificate)

    static func hostKey(host: String, port: Int) -> String { "\(host.lowercased()):\(port)" }

    var approvedExceptions: [String: String] {
        (defaults.dictionary(forKey: exceptionsKey) as? [String: String]) ?? [:]
    }

    func approve(leafSHA256: String, host: String, port: Int) {
        var d = approvedExceptions
        d[Self.hostKey(host: host, port: port)] = leafSHA256.lowercased()
        defaults.set(d, forKey: exceptionsKey)
    }

    func removeAllExceptions() { defaults.removeObject(forKey: exceptionsKey) }

    // MARK: Evaluation

    func evaluate(trust: SecTrust, host: String, port: Int) -> TrustDecision {
        TrustEvaluator.evaluate(trust: trust, host: host, port: port,
                                pinnedCAs: pinnedCACertificates(), approved: approvedExceptions)
    }
}

enum TrustEvaluator {
    static func leafCertificate(_ trust: SecTrust) -> SecCertificate? {
        (SecTrustCopyCertificateChain(trust) as? [SecCertificate])?.first
    }

    static func evaluate(trust: SecTrust, host: String, port: Int,
                         pinnedCAs: [SecCertificate], approved: [String: String]) -> TrustDecision {
        // 1. System trust (includes user-installed, fully trusted mkcert root profiles).
        if SecTrustEvaluateWithError(trust, nil) { return .systemTrusted }

        let leaf = leafCertificate(trust)
        let leafFP = leaf.map { CertificateParsing.fingerprint(of: $0) }
        let summary = leaf.flatMap { SecCertificateCopySubjectSummary($0) as String? }

        // 2. Imported root CA as the only anchor; the SSL policy (host name) set by URLSession stays.
        if !pinnedCAs.isEmpty {
            SecTrustSetAnchorCertificates(trust, pinnedCAs as CFArray)
            SecTrustSetAnchorCertificatesOnly(trust, true)
            if SecTrustEvaluateWithError(trust, nil) { return .pinnedCA }
        }

        // 3. Exact leaf certificate approved by the user for this host:port.
        if let fp = leafFP, approved[TrustStore.hostKey(host: host, port: port)] == fp {
            return .approvedException
        }
        return .rejected(leafSHA256: leafFP, summary: summary)
    }
}
