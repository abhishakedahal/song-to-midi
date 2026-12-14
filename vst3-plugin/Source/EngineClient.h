#pragma once

#include <JuceHeader.h>
#include <atomic>
#include <functional>
#include <vector>

struct TranscribedMidiNote
{
    int pitch = 36;
    double startBeats = 0.0;
    double durationBeats = 0.25;
    int velocity = 100;
};

struct EngineStatusSnapshot
{
    bool engineOnline = false;
    bool cudaAvailable = false;
    juce::String state = "idle";
    double progress = 0.0;
    juce::String message = "Ready";
    juce::String jobId;
    double estimatedBpm = 120.0;
    int timeSigNum = 4;
    int timeSigDen = 4;
    int barCount = 0;
    juce::String subdivision = "1/16";
    double clipLengthBeats = 16.0;
    int hitCount = 0;
    juce::File exportedTempMidi;
};

struct AnalysisSettings
{
    juce::String filePath;
    double bpmOverride = 0.0;
    int timeSigNum = 4;
    int timeSigDen = 4;
    juce::String subdivision = "auto";
    double quantizationStrength = 1.0;
    juce::String separationBackend = "demucs";
    juce::String detectionBackend = "hybrid";
    bool detectGhostNotes = true;
    juce::String midiMode = "single_track";
};

class EngineClient : private juce::Thread
{
public:
    explicit EngineClient(juce::String baseUrl = "http://127.0.0.1:8742");
    ~EngineClient() override;

    void setOnStateChanged(std::function<void(const EngineStatusSnapshot&, const std::vector<TranscribedMidiNote>&)> cb);

    void checkHealthAsync();
    void startAnalysisAsync(const AnalysisSettings& settings);
    void requantizeAsync(const AnalysisSettings& settings);
    void exportMidiAsync(const juce::File& targetFile, const juce::String& mode);

    EngineStatusSnapshot getSnapshot() const;
    std::vector<TranscribedMidiNote> getNotes() const;
    juce::String getBaseUrl() const { return baseUrl; }

private:
    enum class TaskType { None, Health, Analyze, Poll, Requantize, Export };

    void run() override;
    juce::var httpJson(const juce::String& endpoint, const juce::String& method, const juce::var& body, int& statusCodeOut);
    bool httpDownloadFile(const juce::String& endpoint, const juce::var& body, const juce::File& destFile);
    void fetchAbletonNotesAndTempMidi(const juce::String& jobId, const juce::String& mode);
    void notifyListener();

    juce::String baseUrl;
    mutable juce::CriticalSection lock;
    EngineStatusSnapshot snapshot;
    std::vector<TranscribedMidiNote> notes;
    std::function<void(const EngineStatusSnapshot&, const std::vector<TranscribedMidiNote>&)> onStateChanged;

    TaskType pendingTask = TaskType::None;
    AnalysisSettings pendingSettings;
    juce::File pendingExportFile;
    juce::String pendingExportMode = "single_track";
    juce::WaitableEvent wakeEvent;
};

