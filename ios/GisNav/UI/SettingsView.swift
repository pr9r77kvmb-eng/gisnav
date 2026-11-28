import SwiftUI

struct SettingsView: View {
    @EnvironmentObject private var settings: AppSettings
    @EnvironmentObject private var nmea: NMEAService
    @Environment(\.dismiss) private var dismiss
    @State private var portText = ""
    @State private var trustMessage: String?

    var body: some View {
        Form {
            Section(header: Text("NMEA 0183 over Wi-Fi"),
                    footer: Text("Drives the position dot from the boat's GPS when a fix is newer than 5 s; otherwise the phone GPS is used. TCP is recommended. UDP receives only datagrams sent to this iPhone's address: iOS blocks UDP broadcast for apps without Apple's multicast entitlement. Not for navigation.")) {
                Toggle("Use NMEA position", isOn: $settings.nmeaEnabled)
                Picker("Transport", selection: $settings.nmeaTransport) {
                    ForEach(NMEATransport.allCases) { t in Text(t.label).tag(t) }
                }
                TextField("Gateway host (TCP)", text: $settings.nmeaHost)
                    .keyboardType(.URL)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .disabled(settings.nmeaTransport == .udp)
                TextField("Port", text: $portText)
                    .keyboardType(.numberPad)
                    .onChange(of: portText) { v in
                        if let p = Int(v), (1...65535).contains(p), p != settings.nmeaPort { settings.nmeaPort = p }
                    }
                LabeledRow(title: "Status", value: nmea.status)
                LabeledRow(title: "Sentences", value: "\(nmea.fix.sentences) ok, \(nmea.fix.rejected) rejected")
                if let lat = nmea.fix.latitude, let lon = nmea.fix.longitude {
                    LabeledRow(title: "Last fix", value: String(format: "%.5f, %.5f", lat, lon))
                }
                LabeledRow(title: "AIS", value: "\(nmea.fix.aisSentences) sentences seen (not decoded yet)")
            }

            Section("Certificate trust") {
                Button("Forget approved server certificates", role: .destructive) {
                    TrustStore.shared.removeAllExceptions()
                    trustMessage = "Approved certificates removed."
                }
                Button("Remove imported root CAs", role: .destructive) {
                    TrustStore.shared.removeAllCACertificates()
                    trustMessage = "Imported root CAs removed."
                }
                if let m = trustMessage { Text(m).font(.caption) }
            }

            Section {
                Text("GisNav is a planning tool. Not for navigation.").font(.footnote)
            }
        }
        .navigationTitle("Settings")
        .toolbar { Button("Done") { dismiss() } }
        .onAppear { portText = String(settings.nmeaPort) }
    }
}

struct LabeledRow: View {
    let title: String
    let value: String
    var body: some View {
        HStack(alignment: .firstTextBaseline) {
            Text(title)
            Spacer()
            Text(value).foregroundColor(.secondary).multilineTextAlignment(.trailing).font(.callout)
        }
    }
}
