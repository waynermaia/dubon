// Dubon: menu bar app. Starts the engine and lets you pick the voice, pitch and devices.
// Talks to the engine (dubon_engine.py, bundled in Resources) over http://127.0.0.1:18990.
import AppKit
import ServiceManagement

let base = "http://127.0.0.1:18990"
let logDir = NSString(string: "~/Library/Logs/Dubon").expandingTildeInPath

struct Voice: Decodable { let id: String; let name: String }
struct Devices: Decodable { let inputs: [String]; let outputs: [String]; let mic: String; let monitor: String }
struct Status: Decodable {
    let on: Bool; let voice: String?; let tran: Int; let chunk_ms: Int; let chunks: Int; let avg_ms: Int; let error: String
    let monitor: Bool; let monitor_want: Bool; let isolate: Bool; let mic: String; let monitor_device: String
}

final class App: NSObject, NSApplicationDelegate, NSMenuDelegate {
    let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    let menu = NSMenu()
    var voices: [Voice] = []
    var devices: Devices?
    var status: Status?
    var engineUp = false
    var busy = false
    var busyText = "Starting…"
    var polls = 0
    lazy var session: URLSession = {
        let c = URLSessionConfiguration.ephemeral
        c.connectionProxyDictionary = [:]
        c.timeoutIntervalForRequest = 240
        return URLSession(configuration: c)
    }()

    func applicationDidFinishLaunching(_ n: Notification) {
        menu.delegate = self
        item.menu = menu
        refreshIcon()
        // start the engine on launch unless one is already running
        get("/api/status", Status.self) { [weak self] s in
            guard let self else { return }
            if s == nil { self.startEngine() } else { self.poll() }
        }
        Timer.scheduledTimer(withTimeInterval: 3, repeats: true) { [weak self] _ in self?.poll() }
    }

    // MARK: engine API

    func get<T: Decodable>(_ path: String, _ type: T.Type, _ done: @escaping (T?) -> Void) {
        session.dataTask(with: URL(string: base + path)!) { d, _, _ in
            let v = d.flatMap { try? JSONDecoder().decode(T.self, from: $0) }
            DispatchQueue.main.async { done(v) }
        }.resume()
    }

    func post(_ path: String, _ query: [String: String], _ text: String = "Switching…") {
        var c = URLComponents(string: base + path)!
        c.queryItems = query.map { URLQueryItem(name: $0.key, value: $0.value) }
        var r = URLRequest(url: c.url!); r.httpMethod = "POST"
        r.setValue("1", forHTTPHeaderField: "X-Dubon")   // the engine refuses POSTs without it (keeps web pages out)
        busyText = text; busy = true; refreshIcon()
        session.dataTask(with: r) { _, _, _ in
            DispatchQueue.main.async { [weak self] in self?.busy = false; self?.poll() }
        }.resume()
    }

    func poll() {
        polls += 1
        get("/api/status", Status.self) { [weak self] s in
            guard let self else { return }
            self.engineUp = s != nil; self.status = s
            if s != nil && (self.voices.isEmpty || self.polls % 5 == 0) {
                self.get("/api/voices", [Voice].self) { v in if let v { self.voices = v } }
                self.get("/api/devices", Devices.self) { d in if let d { self.devices = d } }
            }
            self.refreshIcon()
        }
    }

    func refreshIcon() {
        let on = engineUp && (status?.on ?? false)
        let name = busy ? "ellipsis.circle" : (on ? "waveform.circle.fill" : (engineUp ? "waveform.circle" : "waveform.slash"))
        let img = NSImage(systemSymbolName: name, accessibilityDescription: "Dubon")
        img?.isTemplate = true
        item.button?.image = img
        item.button?.toolTip = on ? "Dubon: \(voiceName(status?.voice))" : "Dubon is off"
    }

    func voiceName(_ id: String?) -> String { voices.first { $0.id == id }?.name ?? (id.map { "Voice \($0)" } ?? "—") }

    // MARK: menu

    func add(_ m: NSMenu, _ title: String, _ action: Selector?, checked: Bool = false, indent: Int = 0, value: Any? = nil, tag: Int = 0) {
        let it = NSMenuItem(title: title, action: action, keyEquivalent: "")
        it.target = self; it.isEnabled = action != nil; it.state = checked ? .on : .off
        it.indentationLevel = indent; it.representedObject = value; it.tag = tag
        m.addItem(it)
    }

    func menuNeedsUpdate(_ m: NSMenu) {
        m.removeAllItems()
        let on = engineUp && (status?.on ?? false)
        let head: String
        if busy { head = busyText }
        else if on, let s = status { head = "Live · \(voiceName(s.voice)) · pitch \(s.tran > 0 ? "+" : "")\(s.tran)" }
        else if engineUp { head = "Starting the voice converter…" }
        else { head = "Off" }
        add(m, head, nil)
        if let s = status, !s.error.isEmpty { add(m, "Error: \(s.error.prefix(70))", nil) }
        else if on, let s = status, s.chunks > 5, Double(s.avg_ms) > Double(s.chunk_ms) * 0.95 { add(m, "This Mac is at its limit, audio may cut out", nil) }
        m.addItem(.separator())
        add(m, engineUp ? "Turn Off" : "Turn On", busy ? nil : #selector(toggleEngine))

        if engineUp, let s = status {
            m.addItem(.separator())
            add(m, "Voice", nil)
            if voices.isEmpty { add(m, "No voice models loaded yet", nil, indent: 1) }
            for v in voices { add(m, v.name, #selector(pickVoice(_:)), checked: s.voice == v.id, indent: 1, value: v.id) }

            let pitch = NSMenu()
            for t in -6...6 { add(pitch, t > 0 ? "+\(t)" : "\(t)", #selector(pickPitch(_:)), checked: s.tran == t, tag: t) }
            let pi = NSMenuItem(title: "Pitch", action: nil, keyEquivalent: ""); pi.submenu = pitch; m.addItem(pi)

            m.addItem(.separator())
            let missing = s.monitor_want && !s.monitor
            add(m, missing ? "Monitor (output not connected)" : "Monitor (hear yourself)", #selector(toggleMonitor), checked: s.monitor_want)
            add(m, "Voice Isolation (beta)", #selector(toggleIsolate), checked: s.isolate)

            if let d = devices {
                let mic = NSMenu()
                add(mic, "System default", #selector(pickMic(_:)), checked: d.mic.isEmpty, value: "")
                mic.addItem(.separator())
                for n in d.inputs { add(mic, n, #selector(pickMic(_:)), checked: !d.mic.isEmpty && s.mic == n, value: n) }
                let mi = NSMenuItem(title: "Microphone", action: nil, keyEquivalent: ""); mi.submenu = mic; m.addItem(mi)

                let out = NSMenu()
                add(out, "System default", #selector(pickMonitor(_:)), checked: d.monitor.isEmpty, value: "")
                out.addItem(.separator())
                for n in d.outputs { add(out, n, #selector(pickMonitor(_:)), checked: !d.monitor.isEmpty && s.monitor_device == n, value: n) }
                let oi = NSMenuItem(title: "Monitor Output", action: nil, keyEquivalent: ""); oi.submenu = out; m.addItem(oi)
            }
        }
        m.addItem(.separator())
        add(m, "Open at Login", #selector(toggleLogin), checked: SMAppService.mainApp.status == .enabled)
        add(m, "Show Logs", #selector(showLogs))
        let q = NSMenuItem(title: "Quit Dubon", action: #selector(quit), keyEquivalent: "q"); q.target = self; m.addItem(q)
    }

    // MARK: actions

    func start(voice: String, tran: Int, monitor: Bool? = nil) {
        let mon = monitor ?? status?.monitor_want ?? false
        post("/api/start", ["voice": voice, "tran": String(tran), "monitor": mon ? "1" : "0"])
    }
    @objc func pickVoice(_ s: NSMenuItem) {
        guard let id = s.representedObject as? String else { return }
        start(voice: id, tran: UserDefaults.standard.object(forKey: "pitch_\(id)") as? Int ?? 0)   // each voice remembers its pitch
    }
    @objc func pickPitch(_ s: NSMenuItem) {
        guard let v = status?.voice else { return }
        UserDefaults.standard.set(s.tag, forKey: "pitch_\(v)")
        start(voice: v, tran: s.tag)
    }
    @objc func toggleMonitor() {
        guard let s = status, let v = s.voice else { return }
        start(voice: v, tran: s.tran, monitor: !s.monitor_want)
    }
    @objc func toggleIsolate() { post("/api/isolate", ["on": (status?.isolate ?? false) ? "0" : "1"]) }
    @objc func pickMic(_ s: NSMenuItem) { post("/api/devices", ["mic": s.representedObject as? String ?? ""]) }
    @objc func pickMonitor(_ s: NSMenuItem) { post("/api/devices", ["monitor": s.representedObject as? String ?? ""]) }

    @objc func toggleEngine() { engineUp ? stopEngine() : startEngine() }

    func shell(_ cmd: String) {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/zsh"); p.arguments = ["-c", cmd]
        try? p.run(); p.waitUntilExit()
    }

    func startEngine() {
        guard let res = Bundle.main.resourcePath else { return }
        let python = ["/opt/homebrew/bin/python3", "/usr/local/bin/python3", "/usr/bin/python3"]
            .first { FileManager.default.isExecutableFile(atPath: $0) } ?? "python3"
        busyText = "Starting…"; busy = true; refreshIcon()
        // nohup: the engine outlives a crash of this app; it only stops when you turn it off or quit
        shell("mkdir -p '\(logDir)' && cd '\(res)' && nohup '\(python)' -u dubon_engine.py > '\(logDir)/engine.log' 2>&1 &")
        let t0 = Date()
        Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] t in
            guard let self else { t.invalidate(); return }
            self.poll()
            if (self.engineUp && (self.status?.on ?? false)) || Date().timeIntervalSince(t0) > 240 {
                t.invalidate(); self.busy = false; self.refreshIcon()
            }
        }
    }

    func stopEngine() {
        shell("kill $(/usr/sbin/lsof -t -iTCP:18990 -sTCP:LISTEN) 2>/dev/null; sleep 1; pkill -x dubon-audio; true")
        engineUp = false; status = nil; refreshIcon()
    }

    @objc func showLogs() { NSWorkspace.shared.open(URL(fileURLWithPath: logDir)) }

    @objc func toggleLogin() {
        let s = SMAppService.mainApp
        do { if s.status == .enabled { try s.unregister() } else { try s.register() } }
        catch { NSSound.beep() }
    }

    @objc func quit() {
        if engineUp { stopEngine() }
        NSApp.terminate(nil)
    }
}

let app = NSApplication.shared
let delegate = App()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.run()
