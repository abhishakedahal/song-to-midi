#pragma once

#include <JuceHeader.h>
#include "PluginProcessor.h"

class MiniDrumGridPreview : public juce::Component
{
public:
    void setData(const std::vector<TranscribedMidiNote>& notes, double clipBeats);
    void setPlayheadBeat(double beat);
    void paint(juce::Graphics& g) override;

private:
    std::vector<TranscribedMidiNote> displayNotes;
    double clipLengthBeats = 16.0;
    double playheadBeat = 0.0;
};

class DraggableMidiHandle : public juce::Component
{
public:
    void setMidiFile(const juce::File& file);
    void paint(juce::Graphics& g) override;
    void mouseDrag(const juce::MouseEvent& e) override;

private:
    juce::File midiFile;
    bool dragStarted = false;
};

class AIDrumTranscriberAudioProcessorEditor : public juce::AudioProcessorEditor,
                                            public juce::FileDragAndDropTarget,
                                            private juce::Timer
{
public:
    explicit AIDrumTranscriberAudioProcessorEditor(AIDrumTranscriberAudioProcessor&);
    ~AIDrumTranscriberAudioProcessorEditor() override;

    void paint(juce::Graphics&) override;
    void resized() override;

    bool isInterestedInFileDrag(const juce::StringArray& files) override;
    void filesDropped(const juce::StringArray& files, int x, int y) override;

private:
    void timerCallback() override;
    AnalysisSettings collectSettings() const;
    void refreshFromSnapshot(const EngineStatusSnapshot& snap, const std::vector<TranscribedMidiNote>& notes);

    AIDrumTranscriberAudioProcessor& processorRef;
    std::unique_ptr<juce::FileChooser> fileChooser;

    juce::String selectedFilePath;
    double currentProgress = 0.0;

    juce::Label titleLabel, healthLabel, fileLabel, stateLabel, statsLabel;
    juce::TextButton selectFileBtn { "Select Audio..." };
    juce::TextButton analyzeBtn { "Analyse" };
    juce::TextButton requantizeBtn { "Apply Grid" };
    juce::TextButton exportBtn { "Export .mid..." };
    juce::TextButton reviewBtn { "Review Studio" };

    juce::ComboBox sepCombo, detCombo, tsCombo, subdivCombo, strengthCombo, modeCombo;
    juce::TextEditor bpmInput;
    juce::ToggleButton ghostToggle { "Ghost Notes" };
    juce::ToggleButton loopToggle { "Loop MIDI Out" };
    juce::ToggleButton previewToggle { "Built-in Preview" };

    juce::ProgressBar progressBar { currentProgress };
    MiniDrumGridPreview gridPreview;
    DraggableMidiHandle dragMidiHandle;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(AIDrumTranscriberAudioProcessorEditor)
};

