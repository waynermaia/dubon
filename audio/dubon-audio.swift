// dubon-audio: audio input/output helper for the Dubon engine.
//
// Devices are addressed by NAME (regex), never by index: macOS renumbers devices whenever
// something is plugged in or out. All streams are 16-bit signed little-endian, mono, 48 kHz.
//
//   dubon-audio list             print "in<TAB>name" / "out<TAB>name" for every device ("vin"/"vout" if virtual)
//   dubon-audio which in|out P   print the name of the device that pattern P resolves to
//   dubon-audio in  P            capture device P and write PCM to stdout
//   dubon-audio invp P           same, through Apple's voice processing (noise reduction)
//   dubon-audio out P            read PCM from stdin and play it on device P
//   dubon-audio full P           set volume to 100% and unmute every device matching P
//   dubon-audio tail             filter: stdin PCM -> natural tail -> stdout (for testing)
//
// A pattern is a case-insensitive regex on the device name, "default" for the system default
// (skipping virtual devices), or "uid:<device UID>" for hidden devices.
//
// Capture and playback use a CoreAudio IOProc directly. AVAudioEngine was tried first and can
// get stuck in an endless configuration-change loop with some USB microphones.
// Streams rebuild themselves if the device is reconfigured or stalls, and the process exits
// with a non-zero status if the device disappears (the engine then restarts the pipeline).
import AVFoundation
import CoreAudio

func log(_ s: String) {
    let f = DateFormatter(); f.dateFormat = "HH:mm:ss"
    let who = CommandLine.arguments.dropFirst().joined(separator: " ")
    FileHandle.standardError.write("\(f.string(from: Date())) dubon-audio \(who): \(s)\n".data(using: .utf8)!)
}

// MARK: - Device lookup

func devName(_ id: AudioDeviceID) -> String {
    var a = AudioObjectPropertyAddress(mSelector: kAudioObjectPropertyName, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    var s: Unmanaged<CFString>?
    var size = UInt32(MemoryLayout<Unmanaged<CFString>?>.size)
    guard AudioObjectGetPropertyData(id, &a, 0, nil, &size, &s) == noErr, let v = s else { return "" }
    return v.takeRetainedValue() as String
}

func devChannels(_ id: AudioDeviceID, _ scope: AudioObjectPropertyScope) -> Int {
    var a = AudioObjectPropertyAddress(mSelector: kAudioDevicePropertyStreamConfiguration, mScope: scope, mElement: kAudioObjectPropertyElementMain)
    var size: UInt32 = 0
    guard AudioObjectGetPropertyDataSize(id, &a, 0, nil, &size) == noErr, size > 0 else { return 0 }
    let p = UnsafeMutableRawPointer.allocate(byteCount: Int(size), alignment: 16); defer { p.deallocate() }
    guard AudioObjectGetPropertyData(id, &a, 0, nil, &size, p) == noErr else { return 0 }
    return UnsafeMutableAudioBufferListPointer(p.assumingMemoryBound(to: AudioBufferList.self)).reduce(0) { $0 + Int($1.mNumberChannels) }
}

func devRate(_ id: AudioDeviceID) -> Double {
    var a = AudioObjectPropertyAddress(mSelector: kAudioDevicePropertyNominalSampleRate, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    var r: Float64 = 0; var size = UInt32(MemoryLayout<Float64>.size)
    AudioObjectGetPropertyData(id, &a, 0, nil, &size, &r)
    return r
}

func allDevices() -> [(id: AudioDeviceID, name: String, ins: Int, outs: Int)] {
    var a = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyDevices, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    var size: UInt32 = 0
    AudioObjectGetPropertyDataSize(AudioObjectID(kAudioObjectSystemObject), &a, 0, nil, &size)
    var ids = [AudioDeviceID](repeating: 0, count: Int(size) / MemoryLayout<AudioDeviceID>.size)
    AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &a, 0, nil, &size, &ids)
    return ids.map { ($0, devName($0), devChannels($0, kAudioDevicePropertyScopeInput), devChannels($0, kAudioDevicePropertyScopeOutput)) }
}

func devTransport(_ id: AudioDeviceID) -> UInt32 {
    var a = AudioObjectPropertyAddress(mSelector: kAudioDevicePropertyTransportType, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    var t: UInt32 = 0; var size = UInt32(MemoryLayout<UInt32>.size)
    AudioObjectGetPropertyData(id, &a, 0, nil, &size, &t)
    return t
}

/// Virtual devices are never a sensible "default" microphone or monitor: picking one would
/// feed the converted voice back into itself.
func isVirtual(_ id: AudioDeviceID) -> Bool {
    let t = devTransport(id)
    return t == kAudioDeviceTransportTypeVirtual || t == kAudioDeviceTransportTypeAggregate || t == kAudioDeviceTransportTypeUnknown
}

/// The system default device, unless it is virtual; then the built-in one, then any real one.
func defaultDevice(output: Bool) -> AudioDeviceID? {
    var a = AudioObjectPropertyAddress(mSelector: output ? kAudioHardwarePropertyDefaultOutputDevice : kAudioHardwarePropertyDefaultInputDevice,
                                       mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    var id = AudioDeviceID(0); var size = UInt32(MemoryLayout<AudioDeviceID>.size)
    if AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &a, 0, nil, &size, &id) == noErr, id != 0, !isVirtual(id) { return id }
    let real = allDevices().filter { (output ? $0.outs : $0.ins) > 0 && !isVirtual($0.id) }
    return (real.first { devTransport($0.id) == kAudioDeviceTransportTypeBuiltIn } ?? real.first)?.id
}

func findDevice(_ pattern: String, output: Bool) -> AudioDeviceID? {
    if pattern == "default" { return defaultDevice(output: output) }
    if pattern.hasPrefix("uid:") {   // hidden devices are not listed: look them up by UID
        var uid = String(pattern.dropFirst(4)) as CFString
        var id = AudioDeviceID(0); var size = UInt32(MemoryLayout<AudioDeviceID>.size)
        var a = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyTranslateUIDToDevice, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
        let st = withUnsafeMutablePointer(to: &uid) { AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &a, UInt32(MemoryLayout<CFString>.size), $0, &size, &id) }
        return st == noErr && id != 0 ? id : nil
    }
    guard let rx = try? NSRegularExpression(pattern: pattern, options: .caseInsensitive) else { return nil }
    return allDevices().first { d in
        (output ? d.outs : d.ins) > 0 && rx.firstMatch(in: d.name, range: NSRange(d.name.startIndex..., in: d.name)) != nil
    }?.id
}

func writeAll(_ p: UnsafeRawPointer, _ count: Int) {
    var off = 0
    while off < count { let w = write(1, p + off, count - off); if w <= 0 { exit(0) }; off += w }
}

// MARK: - Capture

final class In {
    let pattern: String
    var dev: AudioDeviceID = 0
    var procID: AudioDeviceIOProcID?
    let lock = NSLock()
    var frames: Int64 = 0, last: Int64 = -1, stalled = 0, rebuilds = 0
    let outFmt = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 48000, channels: 1, interleaved: true)!

    init(_ p: String) { pattern = p }

    func teardown() {
        if let p = procID { AudioDeviceStop(dev, p); AudioDeviceDestroyIOProcID(dev, p); procID = nil }
    }

    func build(_ why: String) -> Bool {
        teardown()
        guard let d = findDevice(pattern, output: false) else { log("device not found"); return false }
        dev = d
        let rate = devRate(d)
        guard rate > 0 else { log("invalid sample rate"); return false }
        let monoFmt = AVAudioFormat(standardFormatWithSampleRate: rate, channels: 1)!
        let conv = AVAudioConverter(from: monoFmt, to: outFmt)!
        let outFmt = self.outFmt
        var pid: AudioDeviceIOProcID?
        let st = AudioDeviceCreateIOProcIDWithBlock(&pid, d, nil) { [self] _, inData, _, _, _ in
            let abl = UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: inData))
            guard let first = abl.first, first.mNumberChannels > 0, first.mData != nil else { return }
            let n = Int(first.mDataByteSize) / (4 * Int(first.mNumberChannels)); guard n > 0 else { return }
            let mono = AVAudioPCMBuffer(pcmFormat: monoFmt, frameCapacity: AVAudioFrameCount(n))!
            mono.frameLength = AVAudioFrameCount(n)
            let dst = mono.floatChannelData![0]
            var total = 0
            for i in 0..<n { dst[i] = 0 }
            for b in abl {   // interleaved float32 per buffer: mix every channel down to mono
                let ch = Int(b.mNumberChannels); guard ch > 0, let d = b.mData, Int(b.mDataByteSize) >= n * ch * 4 else { continue }
                let f = d.assumingMemoryBound(to: Float32.self)
                for i in 0..<n { var s: Float = 0; for c in 0..<ch { s += f[i * ch + c] }; dst[i] += s }
                total += ch
            }
            if total > 1 { let g = 1 / Float(total); for i in 0..<n { dst[i] *= g } }
            let ob = AVAudioPCMBuffer(pcmFormat: outFmt, frameCapacity: AVAudioFrameCount(Double(n) * 48000 / rate) + 64)!
            var fed = false; var err: NSError?
            conv.convert(to: ob, error: &err) { _, status in
                if fed { status.pointee = .noDataNow; return nil }
                fed = true; status.pointee = .haveData; return mono
            }
            let bytes = Int(ob.frameLength) * 2
            if bytes > 0, let p = ob.int16ChannelData?[0] { writeAll(UnsafeRawPointer(p), bytes) }
            lock.lock(); frames += Int64(n); lock.unlock()
        }
        guard st == noErr, let pid else { log("could not create the capture stream (\(st))"); return false }
        procID = pid
        let s2 = AudioDeviceStart(d, pid)
        guard s2 == noErr else { log("could not start the capture stream (\(s2))"); return false }
        last = -1; stalled = 0
        log("\(why): capturing \(devName(d)) (\(Int(rate)) Hz)")
        return true
    }

    func run() -> Never {
        if !build("start") { exit(2) }
        Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [self] _ in
            guard let now = findDevice(pattern, output: false) else { log("device disappeared"); exit(2) }
            lock.lock(); let f = frames; lock.unlock()
            stalled = f == last ? stalled + 1 : 0; last = f
            var why: String?
            if now != dev { why = "device reconnected" }
            else if stalled >= 2 { why = "capture stalled" }
            if let why {
                rebuilds += 1
                if rebuilds > 10 { log("too many rebuilds, giving up"); exit(3) }
                if !build(why) { exit(2) }
            } else if stalled == 0 { rebuilds = 0 }
        }
        RunLoop.main.run(); exit(0)
    }
}

// MARK: - Capture through Apple's voice processing

/// Uses the VoiceProcessingIO audio unit, which applies the system's native noise reduction.
/// If the user picks "Voice Isolation" under Control Center > Mic Mode, macOS applies that too.
final class InVP {
    let pattern: String
    var unit: AudioUnit?
    var frames: Int64 = 0
    var buf = [Float](repeating: 0, count: 8192)
    init(_ p: String) { pattern = p }

    func run() -> Never {
        guard let dev = findDevice(pattern, output: false) else { log("device not found"); exit(2) }
        var desc = AudioComponentDescription(componentType: kAudioUnitType_Output, componentSubType: kAudioUnitSubType_VoiceProcessingIO,
                                             componentManufacturer: kAudioUnitManufacturer_Apple, componentFlags: 0, componentFlagsMask: 0)
        guard let comp = AudioComponentFindNext(nil, &desc), AudioComponentInstanceNew(comp, &unit) == noErr, let unit else {
            log("voice processing is not available"); exit(2)
        }
        var d = dev
        AudioUnitSetProperty(unit, kAudioOutputUnitProperty_CurrentDevice, kAudioUnitScope_Global, 1, &d, 4)
        var fmt = AudioStreamBasicDescription(mSampleRate: 48000, mFormatID: kAudioFormatLinearPCM,
            mFormatFlags: kAudioFormatFlagIsFloat | kAudioFormatFlagIsPacked, mBytesPerPacket: 4, mFramesPerPacket: 1, mBytesPerFrame: 4,
            mChannelsPerFrame: 1, mBitsPerChannel: 32, mReserved: 0)
        let fmtSize = UInt32(MemoryLayout<AudioStreamBasicDescription>.size)
        AudioUnitSetProperty(unit, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Output, 1, &fmt, fmtSize)
        AudioUnitSetProperty(unit, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Input, 0, &fmt, fmtSize)
        // do not lower the volume of other apps while capturing
        if #available(macOS 14.0, *) {
            var duck = AUVoiceIOOtherAudioDuckingConfiguration(mEnableAdvancedDucking: false, mDuckingLevel: .min)
            AudioUnitSetProperty(unit, kAUVoiceIOProperty_OtherAudioDuckingConfiguration, kAudioUnitScope_Global, 0, &duck,
                                 UInt32(MemoryLayout<AUVoiceIOOtherAudioDuckingConfiguration>.size))
        }
        var agc: UInt32 = 0   // no automatic gain: keep the level the person actually spoke at
        AudioUnitSetProperty(unit, kAUVoiceIOProperty_VoiceProcessingEnableAGC, kAudioUnitScope_Global, 0, &agc, 4)
        var cb = AURenderCallbackStruct(inputProc: { ref, flags, ts, _, n, _ in
            let me = Unmanaged<InVP>.fromOpaque(ref).takeUnretainedValue()
            let count = Int(n); guard count <= me.buf.count, let unit = me.unit else { return noErr }
            let st: OSStatus = me.buf.withUnsafeMutableBytes { raw in
                var abl = AudioBufferList(mNumberBuffers: 1, mBuffers: AudioBuffer(mNumberChannels: 1, mDataByteSize: UInt32(count * 4), mData: raw.baseAddress))
                return AudioUnitRender(unit, flags, ts, 1, n, &abl)
            }
            guard st == noErr else { return st }
            var out = [Int16](repeating: 0, count: count)
            for i in 0..<count { out[i] = Int16(max(-32768, min(32767, me.buf[i] * 32768))) }
            out.withUnsafeBytes { writeAll($0.baseAddress!, $0.count) }
            me.frames += Int64(count)
            return noErr
        }, inputProcRefCon: Unmanaged.passUnretained(self).toOpaque())
        AudioUnitSetProperty(unit, kAudioOutputUnitProperty_SetInputCallback, kAudioUnitScope_Global, 1, &cb, UInt32(MemoryLayout<AURenderCallbackStruct>.size))
        // the unit requires an output; keep it silent (the monitor is played by "out")
        var silent = AURenderCallbackStruct(inputProc: { _, flags, _, _, _, data in
            if let data { for b in UnsafeMutableAudioBufferListPointer(data) { if let p = b.mData { memset(p, 0, Int(b.mDataByteSize)) } } }
            flags.pointee.insert(.unitRenderAction_OutputIsSilence); return noErr
        }, inputProcRefCon: nil)
        AudioUnitSetProperty(unit, kAudioUnitProperty_SetRenderCallback, kAudioUnitScope_Input, 0, &silent, UInt32(MemoryLayout<AURenderCallbackStruct>.size))
        let si = AudioUnitInitialize(unit), ss = AudioOutputUnitStart(unit)
        guard si == noErr, ss == noErr else { log("could not start voice processing (\(si)/\(ss))"); exit(2) }
        let modes = ["standard", "wide spectrum", "voice isolation"]
        log("start: capturing \(devName(dev)) with voice processing (mic mode: \(modes[min(2, AVCaptureDevice.activeMicrophoneMode.rawValue)]))")
        var last: Int64 = -1, stalled = 0
        Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [self] _ in
            if findDevice(pattern, output: false) == nil { log("device disappeared"); exit(2) }
            stalled = frames == last ? stalled + 1 : 0; last = frames
            if stalled >= 5 { log("capture stalled"); exit(3) }   // voice processing takes ~2 s to start
        }
        RunLoop.main.run(); exit(0)
    }
}

// MARK: - Natural tail

/// Voice models cut the end of words short: the level drops ~15 dB within 70 ms and then goes to
/// digital silence, while a real voice takes around 250 ms. This holds the end of each word:
/// when the level collapses, whatever the model produced in the tail is amplified (up to a cap)
/// so it decays at a natural rate. It leaves the signal alone while the person is speaking and
/// lets go immediately when the next word starts.
final class Tail {
    let maxGain: Float
    let look = 480                                   // 10 ms look-ahead, to release before the next word
    var delay = [Float](repeating: 0, count: 480); var di = 0
    var pw: Float = 0                                // mean power (~15 ms window)
    var tgt: Float = 0                               // slow-release level: the tail we want
    var gain: Float = 1
    let pc = Float(exp(-1 / (0.015 * 48000)))
    let rel: Float                                   // tail decay per sample
    let up = Float(1 - exp(-1 / (0.020 * 48000))), down = Float(1 - exp(-1 / (0.002 * 48000)))

    init(maxDB: Double, dbPerSec: Double) {
        maxGain = Float(pow(10, maxDB / 20)); rel = Float(pow(10, -(dbPerSec / 20) / 48000))
    }

    func process(_ x: Float) -> Float {
        pw = pw * pc + x * x * (1 - pc)
        let env = pw.squareRoot()
        tgt = max(env, tgt * rel)
        var g = tgt / max(env, 1e-5)
        if g > maxGain { g = maxGain }
        if tgt < 0.0006 { g = 1 }                    // below -64 dB it is only hiss: do not amplify
        gain += (g - gain) * (g < gain ? down : up)
        let y = delay[di] * gain
        delay[di] = x; di = (di + 1) % look
        return y
    }
}

/// DUBON_TAIL_DB: maximum boost in dB (default 15, 0 disables). DUBON_TAIL_RATE: decay in dB/s (default 60).
func makeTail() -> Tail? {
    let env = ProcessInfo.processInfo.environment
    let db = Double(env["DUBON_TAIL_DB"] ?? "") ?? 15
    let rate = Double(env["DUBON_TAIL_RATE"] ?? "") ?? 60
    return db > 0 ? Tail(maxDB: db, dbPerSec: rate) : nil
}

// MARK: - Playback

final class Out {
    let pattern: String
    var dev: AudioDeviceID = 0
    var procID: AudioDeviceIOProcID?
    let lock = NSLock()
    let cap = 144000                                 // ring buffer: 3 s of mono 48 kHz
    var ring = [Float](repeating: 0, count: 144000)
    var rd = 0, count = 0
    var primed = false
    var frac: Double = 0, step: Double = 1
    var calls: Int64 = 0, lastCalls: Int64 = -1, stalled = 0, rebuilds = 0, underruns = 0

    init(_ p: String) { pattern = p }

    func teardown() {
        if let p = procID { AudioDeviceStop(dev, p); AudioDeviceDestroyIOProcID(dev, p); procID = nil }
    }

    func build(_ why: String) -> Bool {
        teardown()
        guard let d = findDevice(pattern, output: true) else { log("device not found"); return false }
        dev = d
        let rate = devRate(d)
        guard rate > 0 else { log("invalid sample rate"); return false }
        lock.lock(); step = 48000 / rate; frac = 0; primed = false; lock.unlock()
        var pid: AudioDeviceIOProcID?
        let st = AudioDeviceCreateIOProcIDWithBlock(&pid, d, nil) { [self] _, _, _, outData, _ in
            let abl = UnsafeMutableAudioBufferListPointer(outData)
            guard let first = abl.first, first.mNumberChannels > 0 else { return }
            let n = Int(first.mDataByteSize) / (4 * Int(first.mNumberChannels))
            lock.lock()
            calls += 1
            // only start (or resume) playing with 0.25 s queued, to avoid stutter
            if !primed && count >= 12000 { primed = true }
            for i in 0..<n {
                var v: Float = 0
                if primed {
                    if count >= 2 {
                        let a = ring[rd], b = ring[(rd + 1) % cap]
                        v = a + (b - a) * Float(frac)
                        frac += step
                        while frac >= 1 && count > 0 { frac -= 1; rd = (rd + 1) % cap; count -= 1 }
                    } else { primed = false; underruns += 1 }
                }
                for buf in abl {
                    let ch = Int(buf.mNumberChannels); guard ch > 0, let d = buf.mData, Int(buf.mDataByteSize) >= (i + 1) * ch * 4 else { continue }
                    let f = d.assumingMemoryBound(to: Float32.self)
                    for c in 0..<ch { f[i * ch + c] = v }
                }
            }
            lock.unlock()
        }
        guard st == noErr, let pid else { log("could not create the playback stream (\(st))"); return false }
        procID = pid
        let s2 = AudioDeviceStart(d, pid)
        guard s2 == noErr else { log("could not start the playback stream (\(s2))"); return false }
        lastCalls = -1; stalled = 0
        log("\(why): playing on \(devName(d)) (\(Int(rate)) Hz)")
        return true
    }

    func run() -> Never {
        if !build("start") { exit(2) }
        Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [self] _ in
            guard let now = findDevice(pattern, output: true) else { log("device disappeared"); exit(2) }
            lock.lock(); let c = calls; let u = underruns; underruns = 0; lock.unlock()
            stalled = c == lastCalls ? stalled + 1 : 0; lastCalls = c
            if u > 0 { log("queue ran dry \(u)x (conversion fell behind)") }
            var why: String?
            if now != dev { why = "device reconnected" }
            else if stalled >= 2 { why = "playback stalled" }
            if let why {
                rebuilds += 1
                if rebuilds > 10 { log("too many rebuilds, giving up"); exit(3) }
                if !build(why) { exit(2) }
            } else if stalled == 0 { rebuilds = 0 }
        }
        Thread.detachNewThread { [self] in
            let frames = 2400, bytes = frames * 2
            var raw = [UInt8](repeating: 0, count: bytes)
            var tmp = [Float](repeating: 0, count: frames)
            let tail = makeTail()
            while true {
                var got = 0
                while got < bytes {
                    let n = raw.withUnsafeMutableBytes { read(0, $0.baseAddress! + got, bytes - got) }
                    if n <= 0 { exit(0) }
                    got += n
                }
                raw.withUnsafeBytes { p in
                    let s = p.bindMemory(to: Int16.self)
                    for i in 0..<frames {
                        var y = Float(s[i]) / 32768
                        if let tail { y = tail.process(y) }
                        y *= 1.6                                    // make-up gain: converted voices come out quiet
                        let a = abs(y)
                        if a > 0.7 { y = (y < 0 ? -1 : 1) * (0.7 + 0.25 * tanh((a - 0.7) / 0.25)) }  // soft limiter, 0.95 ceiling
                        tmp[i] = y
                    }
                }
                lock.lock()
                if count + frames > 96000 {   // more than 2 s queued: drop the oldest, keep ~0.6 s
                    let drop = count - 28800; rd = (rd + drop) % cap; count -= drop
                }
                var w = (rd + count) % cap
                for i in 0..<frames { ring[w] = tmp[i]; w = (w + 1) % cap }
                count += frames
                lock.unlock()
            }
        }
        RunLoop.main.run(); exit(0)
    }
}

// MARK: - Main

signal(SIGPIPE, SIG_IGN)
let args = CommandLine.arguments
let usage = "usage: dubon-audio list | which in|out <pattern> | in <pattern> | invp <pattern> | out <pattern> | full <pattern> | tail\n"

if args.count == 2, args[1] == "list" {
    for d in allDevices() {
        let v = isVirtual(d.id) ? "v" : ""
        if d.ins > 0 { print("\(v)in\t\(d.name)") }
        if d.outs > 0 { print("\(v)out\t\(d.name)") }
    }
} else if args.count == 4, args[1] == "which", ["in", "out"].contains(args[2]) {
    guard let d = findDevice(args[3], output: args[2] == "out") else { exit(1) }
    print(devName(d))
} else if args.count == 3, args[1] == "full" {
    // some call apps lower the volume of the "microphone" they are given
    guard let rx = try? NSRegularExpression(pattern: args[2], options: .caseInsensitive) else { exit(64) }
    for d in allDevices() where rx.firstMatch(in: d.name, range: NSRange(d.name.startIndex..., in: d.name)) != nil {
        for scope in [kAudioDevicePropertyScopeOutput, kAudioDevicePropertyScopeInput] {
            for el: UInt32 in 0...2 {
                var va = AudioObjectPropertyAddress(mSelector: kAudioDevicePropertyVolumeScalar, mScope: scope, mElement: el)
                if AudioObjectHasProperty(d.id, &va) { var v: Float32 = 1; AudioObjectSetPropertyData(d.id, &va, 0, nil, 4, &v) }
                var ma = AudioObjectPropertyAddress(mSelector: kAudioDevicePropertyMute, mScope: scope, mElement: el)
                if AudioObjectHasProperty(d.id, &ma) { var m: UInt32 = 0; AudioObjectSetPropertyData(d.id, &ma, 0, nil, 4, &m) }
            }
        }
    }
} else if args.count == 2, args[1] == "tail" {
    let t = makeTail(); let data = FileHandle.standardInput.readDataToEndOfFile()
    var out = [Int16](repeating: 0, count: data.count / 2)
    data.withUnsafeBytes { p in
        let s = p.bindMemory(to: Int16.self)
        for i in 0..<out.count { let y = Float(s[i]) / 32768; out[i] = Int16(max(-32768, min(32767, (t?.process(y) ?? y) * 32768))) }
    }
    out.withUnsafeBytes { FileHandle.standardOutput.write(Data($0)) }
} else if args.count == 3, args[1] == "invp" { InVP(args[2]).run() }
else if args.count == 3, args[1] == "in" { In(args[2]).run() }
else if args.count == 3, args[1] == "out" { Out(args[2]).run() }
else { FileHandle.standardError.write(usage.data(using: .utf8)!); exit(64) }
