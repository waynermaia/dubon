// Dubon virtual microphone for macOS.
//
// An audio server plug-in with two devices that share one queue:
//   - "Dubon Microphone": input only, visible. This is what Meet/Slack/Zoom/etc. pick as a microphone.
//   - "Dubon Sink": output only, hidden (never listed in any device picker). Dubon writes the converted
//     voice to it.
// Whatever is written to the sink comes out of the microphone. Built from scratch on libASPL (MIT).

#include <aspl/Driver.hpp>

#include <CoreAudio/AudioServerPlugIn.h>

#include <algorithm>
#include <cstring>
#include <mutex>

namespace {

constexpr UInt32 kSampleRate = 48000;
constexpr UInt32 kChannels = 2;
constexpr SInt64 kRing = 1 << 16;      // frames kept (~1.4 s)
constexpr SInt64 kCushion = 2400;      // slack between writer and readers (50 ms)
constexpr SInt64 kMaxLag = 4 * kCushion;

// Shared queue. Writing advances an absolute counter W; each read asks for a timestamp on the
// microphone's clock, which is mapped to a position in W through an offset shared by every client
// (so several apps reading at the same time get the same audio).
class Pipe
{
public:
    void Write(const Float32* in, UInt32 frames)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        for (UInt32 i = 0; i < frames; i++) {
            const SInt64 p = (written_ + i) % kRing;
            for (UInt32 c = 0; c < kChannels; c++) {
                ring_[p * kChannels + c] = in[i * kChannels + c];
            }
        }
        written_ += frames;
        fresh_ += frames;
    }

    void Read(SInt64 timestamp, Float32* out, UInt32 frames)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        SInt64 pos = timestamp + offset_;
        const SInt64 lag = written_ - pos;
        if (!anchored_ || lag <= 0 || lag > kMaxLag + (SInt64)frames) {
            // not anchored, out of data or too far behind: only re-anchor once there is a cushion of new audio
            if (anchored_) { anchored_ = false; fresh_ = 0; }
            if (fresh_ >= kCushion + (SInt64)frames) {
                offset_ = (written_ - kCushion - (SInt64)frames) - timestamp;
                pos = timestamp + offset_;
                anchored_ = true;
            }
        }
        for (UInt32 i = 0; i < frames; i++) {
            const SInt64 p = pos + i;
            const bool ok = anchored_ && p >= 0 && p < written_ && p >= written_ - kRing;
            for (UInt32 c = 0; c < kChannels; c++) {
                out[i * kChannels + c] = ok ? ring_[(p % kRing) * kChannels + c] : 0.0f;
            }
        }
    }

private:
    std::mutex mutex_;
    Float32 ring_[kRing * kChannels] = {};
    SInt64 written_ = 0;
    SInt64 fresh_ = 0;
    SInt64 offset_ = 0;
    bool anchored_ = false;
};

Pipe gPipe;

class SinkHandler : public aspl::IORequestHandler
{
public:
    void OnWriteMixedOutput(const std::shared_ptr<aspl::Stream>&, Float64, Float64,
        const void* bytes, UInt32 bytesCount) override
    {
        gPipe.Write((const Float32*)bytes, bytesCount / (sizeof(Float32) * kChannels));
    }
};

class MicHandler : public aspl::IORequestHandler
{
public:
    void OnReadClientInput(const std::shared_ptr<aspl::Client>&, const std::shared_ptr<aspl::Stream>&,
        Float64, Float64 timestamp, void* bytes, UInt32 bytesCount) override
    {
        gPipe.Read((SInt64)timestamp, (Float32*)bytes, bytesCount / (sizeof(Float32) * kChannels));
    }
};

class HiddenDevice : public aspl::Device
{
public:
    using aspl::Device::Device;
    bool GetIsHidden() const override { return true; }
};

AudioStreamBasicDescription FloatFormat()
{
    AudioStreamBasicDescription f = {};
    f.mSampleRate = kSampleRate;
    f.mFormatID = kAudioFormatLinearPCM;
    f.mFormatFlags = kAudioFormatFlagIsFloat | kAudioFormatFlagsNativeEndian | kAudioFormatFlagIsPacked;
    f.mBitsPerChannel = 32;
    f.mChannelsPerFrame = kChannels;
    f.mBytesPerFrame = sizeof(Float32) * kChannels;
    f.mFramesPerPacket = 1;
    f.mBytesPerPacket = f.mBytesPerFrame;
    return f;
}

std::shared_ptr<aspl::Driver> CreateDriver()
{
    auto tracer = std::make_shared<aspl::Tracer>(aspl::Tracer::Mode::Noop);
    auto context = std::make_shared<aspl::Context>(tracer);

    aspl::DeviceParameters base;
    base.Manufacturer = "Dubon";
    base.ModelUID = "dubon-virtual-mic";
    base.SampleRate = kSampleRate;
    base.ChannelCount = kChannels;

    // the visible microphone
    aspl::DeviceParameters micParams = base;
    micParams.Name = "Dubon Microphone";
    micParams.DeviceUID = "app.dubon.mic";
    micParams.CanBeDefaultForSystemSounds = false;
    auto mic = std::make_shared<aspl::Device>(context, micParams);
    aspl::StreamParameters micStream;
    micStream.Direction = aspl::Direction::Input;
    micStream.Format = FloatFormat();
    mic->AddStreamAsync(micStream);   // no volume/mute controls: no app can turn the microphone down
    mic->SetIOHandler(std::make_shared<MicHandler>());

    // the hidden output Dubon sends the converted voice to
    aspl::DeviceParameters sinkParams = base;
    sinkParams.Name = "Dubon Sink";
    sinkParams.DeviceUID = "app.dubon.sink";
    sinkParams.CanBeDefault = false;
    sinkParams.CanBeDefaultForSystemSounds = false;
    auto sink = std::make_shared<HiddenDevice>(context, sinkParams);
    aspl::StreamParameters sinkStream;
    sinkStream.Direction = aspl::Direction::Output;
    sinkStream.Format = FloatFormat();
    sink->AddStreamAsync(sinkStream);
    sink->SetIOHandler(std::make_shared<SinkHandler>());

    auto plugin = std::make_shared<aspl::Plugin>(context);
    plugin->AddDevice(mic);
    plugin->AddDevice(sink);

    return std::make_shared<aspl::Driver>(context, plugin);
}

} // namespace

extern "C" void* DubonEntryPoint(CFAllocatorRef, CFUUIDRef typeUUID)
{
    if (!CFEqual(typeUUID, kAudioServerPlugInTypeUUID)) {
        return nullptr;
    }
    static std::shared_ptr<aspl::Driver> driver = CreateDriver();
    return driver->GetReference();
}
