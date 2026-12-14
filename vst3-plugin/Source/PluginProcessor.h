#pragma once

#include <JuceHeader.h>
#include "EngineClient.h"
#include <atomic>
#include <vector>

class AIDrumTranscriberAudioProcessor : public juce::AudioProcessor
{
public:
    AIDrumTranscriberAudioProcessor();
    ~AIDrumTranscriberAudioProcessor() override;

    void prepareToPlay(double sampleRate, int samplesPerBlock) override;
    void releaseResources() override;
    bool isBusesLayoutSupported(const BusesLayout& layouts) const override;
    void processBlock(juce::AudioBuffer<float>&, juce::MidiBuffer&) override;

    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override { return true; }

    const juce::String getName() const override { return JucePlugin_Name; }
    bool acceptsMidi() const override { return true; }
    bool producesMidi() const override { return true; }
    bool isMidiEffect() const override { return false; }
    double getTailLengthSeconds() const override { return 0.0; }

    int getNumPrograms() override { return 1; }
    int getCurrentProgram() override { return 0; }
    void setCurrentProgram(int) override {}
    const juce::String getProgramName(int) override { return {}; }
    void changeProgramName(int, const juce::String&) override {}

    void getStateInformation(juce::MemoryBlock& destData) override;
    void setStateInformation(const void* data, int sizeInBytes) override;

    EngineClient& getEngineClient() { return engineClient; }
    void updatePatternNotes(const std::vector<TranscribedMidiNote>& newNotes, double newClipLengthBeats);

    void setLoopPlayback(bool shouldLoop) { loopPlayback.store(shouldLoop); }
    bool getLoopPlayback() const { return loopPlayback.load(); }

    void setMidiOutputEnabled(bool enabled) { midiOutputEnabled.store(enabled); }
    bool getMidiOutputEnabled() const { return midiOutputEnabled.load(); }

    void setInternalPreviewEnabled(bool enabled) { internalPreviewEnabled.store(enabled); }
    bool getInternalPreviewEnabled() const { return internalPreviewEnabled.load(); }

    double getCurrentPlayheadBeat() const { return currentPlayheadBeat.load(); }

private:
    EngineClient engineClient;
    juce::CriticalSection patternLock;
    std::vector<TranscribedMidiNote> activeNotes;
    double clipLengthBeats = 16.0;

    std::atomic<bool> loopPlayback { false };
    std::atomic<bool> midiOutputEnabled { true };
    std::atomic<bool> internalPreviewEnabled { false };
    std::atomic<double> currentPlayheadBeat { 0.0 };

    double currentSampleRate = 44100.0;
    bool wasPlaying = false;

    // Minimal preview click/tone synth state
    double clickEnv = 0.0;
    double clickFreq = 120.0;
    double clickPhase = 0.0;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(AIDrumTranscriberAudioProcessor)
};

