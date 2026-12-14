#include "PluginProcessor.h"
#include "PluginEditor.h"
#include <cmath>

AIDrumTranscriberAudioProcessor::AIDrumTranscriberAudioProcessor()
    : AudioProcessor(BusesProperties().withOutput("Output", juce::AudioChannelSet::stereo(), true))
{
    engineClient.setOnStateChanged([this](const EngineStatusSnapshot& snap, const std::vector<TranscribedMidiNote>& newNotes) {
        if (snap.state == "completed")
            updatePatternNotes(newNotes, snap.clipLengthBeats);
    });
    engineClient.checkHealthAsync();
}

AIDrumTranscriberAudioProcessor::~AIDrumTranscriberAudioProcessor() = default;

void AIDrumTranscriberAudioProcessor::prepareToPlay(double sampleRate, int)
{
    currentSampleRate = sampleRate > 0.0 ? sampleRate : 44100.0;
}

void AIDrumTranscriberAudioProcessor::releaseResources() {}

bool AIDrumTranscriberAudioProcessor::isBusesLayoutSupported(const BusesLayout& layouts) const
{
    return layouts.getMainOutputChannelSet() == juce::AudioChannelSet::stereo()
        || layouts.getMainOutputChannelSet() == juce::AudioChannelSet::mono();
}

void AIDrumTranscriberAudioProcessor::updatePatternNotes(
    const std::vector<TranscribedMidiNote>& newNotes,
    double newClipLengthBeats)
{
    const juce::ScopedLock sl(patternLock);
    activeNotes = newNotes;
    clipLengthBeats = juce::jmax(1.0, newClipLengthBeats);
}

void AIDrumTranscriberAudioProcessor::processBlock(juce::AudioBuffer<float>& buffer, juce::MidiBuffer& midiMessages)
{
    juce::ScopedNoDenormals noDenormals;
    buffer.clear();

    if (!midiOutputEnabled.load())
        return;

    auto* playHead = getPlayHead();
    if (playHead == nullptr)
        return;

    const auto pos = playHead->getPosition();
    if (!pos.hasValue())
        return;

    const bool isPlaying = pos->getIsPlaying();
    if (!isPlaying)
    {
        if (wasPlaying)
        {
            for (int ch = 1; ch <= 16; ++ch)
                midiMessages.addEvent(juce::MidiMessage::allNotesOff(ch), 0);
            wasPlaying = false;
        }
        return;
    }
    wasPlaying = true;

    const double bpm = pos->getBpm().orFallback(120.0);
    const double ppqStart = pos->getPpqPosition().orFallback(0.0);
    const int numSamples = buffer.getNumSamples();
    const double beatsPerSample = (bpm / 60.0) / currentSampleRate;
    const double blockLenBeats = numSamples * beatsPerSample;
    const double ppqEnd = ppqStart + blockLenBeats;

    const juce::ScopedTryLock tryLock(patternLock);
    if (!tryLock.isLocked() || activeNotes.empty())
        return;

    const double len = clipLengthBeats;
    const bool loop = loopPlayback.load();
    currentPlayheadBeat.store(loop ? std::fmod(juce::jmax(0.0, ppqStart), len) : ppqStart);

    auto emitEventIfInRange = [&](double eventBeat, const juce::MidiMessage& msg) {
        double targetBeat = eventBeat;
        if (loop && len > 0.0)
        {
            const double cycle = std::floor(ppqStart / len);
            targetBeat = cycle * len + eventBeat;
            if (targetBeat < ppqStart)
                targetBeat += len;
        }
        if (targetBeat >= ppqStart && targetBeat < ppqEnd)
        {
            const int sampleOffset = juce::jlimit(0, juce::jmax(0, numSamples - 1),
                                                   static_cast<int>(std::llround((targetBeat - ppqStart) / beatsPerSample)));
            midiMessages.addEvent(msg, sampleOffset);

            if (internalPreviewEnabled.load() && msg.isNoteOn())
            {
                clickEnv = msg.getFloatVelocity() * 0.35;
                clickFreq = (msg.getNoteNumber() == 36) ? 70.0 : (msg.getNoteNumber() == 38 ? 220.0 : 950.0);
            }
        }
    };

    for (const auto& note : activeNotes)
    {
        emitEventIfInRange(note.startBeats, juce::MidiMessage::noteOn(10, note.pitch, static_cast<juce::uint8>(note.velocity)));
        emitEventIfInRange(note.startBeats + note.durationBeats, juce::MidiMessage::noteOff(10, note.pitch));
    }

    if (internalPreviewEnabled.load() && clickEnv > 1e-4)
    {
        for (int s = 0; s < numSamples; ++s)
        {
            const float val = static_cast<float>(std::sin(clickPhase) * clickEnv);
            clickPhase += 2.0 * juce::MathConstants<double>::pi * clickFreq / currentSampleRate;
            clickEnv *= 0.9985;
            for (int ch = 0; ch < buffer.getNumChannels(); ++ch)
                buffer.addSample(ch, s, val);
        }
    }
}

juce::AudioProcessorEditor* AIDrumTranscriberAudioProcessor::createEditor()
{
    return new AIDrumTranscriberAudioProcessorEditor(*this);
}

void AIDrumTranscriberAudioProcessor::getStateInformation(juce::MemoryBlock& destData)
{
    juce::ValueTree state("AIDrumTranscriberState");
    state.setProperty("loopPlayback", loopPlayback.load(), nullptr);
    state.setProperty("midiOutputEnabled", midiOutputEnabled.load(), nullptr);
    state.setProperty("internalPreviewEnabled", internalPreviewEnabled.load(), nullptr);
    juce::MemoryOutputStream stream(destData, true);
    state.writeToStream(stream);
}

void AIDrumTranscriberAudioProcessor::setStateInformation(const void* data, int sizeInBytes)
{
    auto tree = juce::ValueTree::readFromData(data, static_cast<size_t>(sizeInBytes));
    if (tree.isValid())
    {
        loopPlayback.store(static_cast<bool>(tree.getProperty("loopPlayback", false)));
        midiOutputEnabled.store(static_cast<bool>(tree.getProperty("midiOutputEnabled", true)));
        internalPreviewEnabled.store(static_cast<bool>(tree.getProperty("internalPreviewEnabled", false)));
    }
}

juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter()
{
    return new AIDrumTranscriberAudioProcessor();
}

