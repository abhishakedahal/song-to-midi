#include "PluginEditor.h"

void MiniDrumGridPreview::setData(const std::vector<TranscribedMidiNote>& notes, double clipBeats)
{
    displayNotes = notes;
    clipLengthBeats = juce::jmax(4.0, clipBeats);
    repaint();
}

void MiniDrumGridPreview::setPlayheadBeat(double beat)
{
    playheadBeat = beat;
    repaint();
}

void MiniDrumGridPreview::paint(juce::Graphics& g)
{
    auto bounds = getLocalBounds().toFloat();
    g.setColour(juce::Colour(0xff131317));
    g.fillRoundedRectangle(bounds, 4.0f);
    g.setColour(juce::Colour(0xff34343d));
    g.drawRoundedRectangle(bounds, 4.0f, 1.0f);

    if (displayNotes.empty())
    {
        g.setColour(juce::Colour(0xff71717a));
        g.setFont(12.0f);
        g.drawFittedText("Detected drum hits will appear here", getLocalBounds(), juce::Justification::centred, 1);
        return;
    }

    const int numBeats = static_cast<int>(std::ceil(clipLengthBeats));
    for (int b = 0; b <= numBeats; ++b)
    {
        const float x = bounds.getX() + static_cast<float>(b / clipLengthBeats) * bounds.getWidth();
        g.setColour(b % 4 == 0 ? juce::Colour(0x44ffffff) : juce::Colour(0x16ffffff));
        g.drawVerticalLine(static_cast<int>(x), bounds.getY() + 2.0f, bounds.getBottom() - 2.0f);
    }

    const int minPitch = 35;
    const int maxPitch = 72;
    for (const auto& n : displayNotes)
    {
        const float normX = static_cast<float>(n.startBeats / clipLengthBeats);
        const float normW = juce::jmax(0.006f, static_cast<float>(n.durationBeats / clipLengthBeats));
        const float normY = 1.0f - juce::jlimit(0.0f, 1.0f, static_cast<float>(n.pitch - minPitch) / static_cast<float>(maxPitch - minPitch));
        const float x = bounds.getX() + normX * bounds.getWidth();
        const float w = juce::jmax(4.0f, normW * bounds.getWidth());
        const float y = bounds.getY() + 4.0f + normY * (bounds.getHeight() - 12.0f);

        const float alpha = 0.35f + 0.65f * (static_cast<float>(n.velocity) / 127.0f);
        g.setColour(juce::Colour(0xffff764d).withAlpha(alpha));
        g.fillRoundedRectangle(x, y, w, 5.0f, 1.5f);
    }

    if (playheadBeat > 0.0)
    {
        const float px = bounds.getX() + static_cast<float>(playheadBeat / clipLengthBeats) * bounds.getWidth();
        g.setColour(juce::Colour(0xff38bdf8));
        g.drawVerticalLine(static_cast<int>(px), bounds.getY(), bounds.getBottom());
    }
}

void DraggableMidiHandle::setMidiFile(const juce::File& file)
{
    midiFile = file;
    dragStarted = false;
    repaint();
}

void DraggableMidiHandle::paint(juce::Graphics& g)
{
    auto b = getLocalBounds().toFloat();
    const bool ready = midiFile.existsAsFile();
    g.setColour(ready ? juce::Colour(0xff1e3a4c) : juce::Colour(0xff202026));
    g.fillRoundedRectangle(b, 4.0f);
    g.setColour(ready ? juce::Colour(0xff38bdf8) : juce::Colour(0xff3a3a44));
    g.drawRoundedRectangle(b, 4.0f, 1.0f);
    g.setColour(ready ? juce::Colour(0xffbae6fd) : juce::Colour(0xff71717a));
    g.setFont(12.0f);
    g.drawFittedText(ready ? "Drag MIDI to Ableton Track" : "Analyse to Enable MIDI Drag",
                     getLocalBounds(), juce::Justification::centred, 1);
}

void DraggableMidiHandle::mouseDrag(const juce::MouseEvent& e)
{
    if (!midiFile.existsAsFile() || dragStarted || e.getDistanceFromDragStart() < 4)
        return;
    dragStarted = true;
    juce::DragAndDropContainer::performExternalDragDropOfFiles({ midiFile.getFullPathName() }, false, this);
}

AIDrumTranscriberAudioProcessorEditor::AIDrumTranscriberAudioProcessorEditor(AIDrumTranscriberAudioProcessor& p)
    : AudioProcessorEditor(&p), processorRef(p)
{
    setSize(680, 440);

    titleLabel.setText("AI DRUM TRANSCRIBER  |  VST3 (Live Lite Ready)", juce::dontSendNotification);
    titleLabel.setFont(juce::FontOptions(15.0f, juce::Font::bold));
    titleLabel.setColour(juce::Label::textColourId, juce::Colour(0xffff764d));
    addAndMakeVisible(titleLabel);

    healthLabel.setJustificationType(juce::Justification::centredRight);
    addAndMakeVisible(healthLabel);

    fileLabel.setText("Drop WAV / MP3 / AIFF here or click Select Audio...", juce::dontSendNotification);
    fileLabel.setColour(juce::Label::textColourId, juce::Colour(0xffa1a1aa));
    addAndMakeVisible(fileLabel);

    stateLabel.setText("idle", juce::dontSendNotification);
    addAndMakeVisible(stateLabel);
    addAndMakeVisible(statsLabel);

    addAndMakeVisible(selectFileBtn);
    addAndMakeVisible(analyzeBtn);
    addAndMakeVisible(requantizeBtn);
    addAndMakeVisible(exportBtn);
    addAndMakeVisible(reviewBtn);
    addAndMakeVisible(progressBar);
    addAndMakeVisible(gridPreview);
    addAndMakeVisible(dragMidiHandle);

    analyzeBtn.setColour(juce::TextButton::buttonColourId, juce::Colour(0xffff764d));
    analyzeBtn.setColour(juce::TextButton::textColourOffId, juce::Colours::black);

    sepCombo.addItemList({ "demucs", "hpss", "none" }, 1);
    sepCombo.setSelectedId(1);
    detCombo.addItemList({ "hybrid", "crnn", "spectral" }, 1);
    detCombo.setSelectedId(1);
    tsCombo.addItemList({ "4/4", "3/4", "6/8" }, 1);
    tsCombo.setSelectedId(1);
    subdivCombo.addItemList({ "auto", "1/4", "1/8", "1/16", "1/32", "1/8T", "1/16T" }, 1);
    subdivCombo.setSelectedId(1);
    strengthCombo.addItemList({ "1.0", "0.75", "0.5", "0.0" }, 1);
    strengthCombo.setSelectedId(1);
    modeCombo.addItemList({ "single_track", "separate_tracks" }, 1);
    modeCombo.setSelectedId(1);

    bpmInput.setTextToShowWhenEmpty("BPM Auto", juce::Colour(0xff71717a));

    ghostToggle.setToggleState(true, juce::dontSendNotification);
    loopToggle.setToggleState(processorRef.getLoopPlayback(), juce::dontSendNotification);
    previewToggle.setToggleState(processorRef.getInternalPreviewEnabled(), juce::dontSendNotification);

    for (auto* c : { static_cast<juce::Component*>(&sepCombo), &detCombo, &tsCombo, &subdivCombo,
                     &strengthCombo, &modeCombo, &bpmInput, &ghostToggle, &loopToggle, &previewToggle })
        addAndMakeVisible(c);

    selectFileBtn.onClick = [this]() {
        fileChooser = std::make_unique<juce::FileChooser>(
            "Select Song (WAV, MP3, AIFF)", juce::File(), "*.wav;*.mp3;*.aiff;*.aif;*.flac;*.ogg");
        fileChooser->launchAsync(juce::FileBrowserComponent::openMode | juce::FileBrowserComponent::canSelectFiles,
            [this](const juce::FileChooser& fc) {
                auto f = fc.getResult();
                if (f.existsAsFile())
                {
                    selectedFilePath = f.getFullPathName();
                    fileLabel.setText(f.getFileName(), juce::dontSendNotification);
                }
            });
    };

    analyzeBtn.onClick = [this]() {
        if (selectedFilePath.isEmpty())
        {
            stateLabel.setText("Select or drop an audio file first.", juce::dontSendNotification);
            return;
        }
        processorRef.getEngineClient().startAnalysisAsync(collectSettings());
    };

    requantizeBtn.onClick = [this]() {
        processorRef.getEngineClient().requantizeAsync(collectSettings());
    };

    exportBtn.onClick = [this]() {
        const auto snap = processorRef.getEngineClient().getSnapshot();
        if (snap.jobId.isEmpty())
            return;
        fileChooser = std::make_unique<juce::FileChooser>("Save Transcribed MIDI", juce::File(), "*.mid");
        fileChooser->launchAsync(juce::FileBrowserComponent::saveMode | juce::FileBrowserComponent::canSelectFiles,
            [this](const juce::FileChooser& fc) {
                auto f = fc.getResult();
                if (f != juce::File())
                    processorRef.getEngineClient().exportMidiAsync(f.withFileExtension(".mid"), modeCombo.getText());
            });
    };

    reviewBtn.onClick = [this]() {
        juce::URL(processorRef.getEngineClient().getBaseUrl()).launchInDefaultBrowser();
    };

    loopToggle.onClick = [this]() { processorRef.setLoopPlayback(loopToggle.getToggleState()); };
    previewToggle.onClick = [this]() { processorRef.setInternalPreviewEnabled(previewToggle.getToggleState()); };

    processorRef.getEngineClient().setOnStateChanged(
        [this](const EngineStatusSnapshot& snap, const std::vector<TranscribedMidiNote>& notes) {
            processorRef.updatePatternNotes(notes, snap.clipLengthBeats);
            refreshFromSnapshot(snap, notes);
        });

    refreshFromSnapshot(processorRef.getEngineClient().getSnapshot(), processorRef.getEngineClient().getNotes());
    startTimerHz(20);
}

AIDrumTranscriberAudioProcessorEditor::~AIDrumTranscriberAudioProcessorEditor()
{
    stopTimer();
}

AnalysisSettings AIDrumTranscriberAudioProcessorEditor::collectSettings() const
{
    AnalysisSettings s;
    s.filePath = selectedFilePath;
    s.bpmOverride = bpmInput.getText().getDoubleValue();
    auto tsParts = juce::StringArray::fromTokens(tsCombo.getText(), "/", "");
    if (tsParts.size() == 2)
    {
        s.timeSigNum = tsParts[0].getIntValue();
        s.timeSigDen = tsParts[1].getIntValue();
    }
    s.subdivision = subdivCombo.getText();
    s.quantizationStrength = strengthCombo.getText().getDoubleValue();
    s.separationBackend = sepCombo.getText();
    s.detectionBackend = detCombo.getText();
    s.detectGhostNotes = ghostToggle.getToggleState();
    s.midiMode = modeCombo.getText();
    return s;
}

void AIDrumTranscriberAudioProcessorEditor::refreshFromSnapshot(
    const EngineStatusSnapshot& snap,
    const std::vector<TranscribedMidiNote>& notes)
{
    healthLabel.setText(snap.engineOnline ? (snap.cudaAvailable ? "Engine: Online (CUDA)" : "Engine: Online (CPU)")
                                          : "Engine: Offline",
                        juce::dontSendNotification);
    healthLabel.setColour(juce::Label::textColourId,
                          snap.engineOnline ? juce::Colour(0xff4ade80) : juce::Colour(0xfff87171));

    currentProgress = snap.progress;
    stateLabel.setText(snap.state + ": " + snap.message, juce::dontSendNotification);
    statsLabel.setText("BPM: " + juce::String(snap.estimatedBpm, 1)
                       + "  |  Meter: " + juce::String(snap.timeSigNum) + "/" + juce::String(snap.timeSigDen)
                       + "  |  Bars: " + juce::String(snap.barCount)
                       + "  |  Grid: " + snap.subdivision
                       + "  |  Hits: " + juce::String(snap.hitCount),
                       juce::dontSendNotification);

    gridPreview.setData(notes, snap.clipLengthBeats);
    dragMidiHandle.setMidiFile(snap.exportedTempMidi);
}

void AIDrumTranscriberAudioProcessorEditor::timerCallback()
{
    gridPreview.setPlayheadBeat(processorRef.getCurrentPlayheadBeat());
}

bool AIDrumTranscriberAudioProcessorEditor::isInterestedInFileDrag(const juce::StringArray& files)
{
    for (const auto& f : files)
    {
        const auto ext = juce::File(f).getFileExtension().toLowerCase();
        if (ext == ".wav" || ext == ".mp3" || ext == ".aiff" || ext == ".aif" || ext == ".flac" || ext == ".ogg")
            return true;
    }
    return false;
}

void AIDrumTranscriberAudioProcessorEditor::filesDropped(const juce::StringArray& files, int, int)
{
    if (files.size() > 0)
    {
        const juce::File f(files[0]);
        selectedFilePath = f.getFullPathName();
        fileLabel.setText(f.getFileName(), juce::dontSendNotification);
    }
}

void AIDrumTranscriberAudioProcessorEditor::paint(juce::Graphics& g)
{
    g.fillAll(juce::Colour(0xff18181b));
    g.setColour(juce::Colour(0xff27272f));
    g.drawRect(getLocalBounds(), 1);
}

void AIDrumTranscriberAudioProcessorEditor::resized()
{
    auto area = getLocalBounds().reduced(12);

    auto header = area.removeFromTop(26);
    titleLabel.setBounds(header.removeFromLeft(440));
    healthLabel.setBounds(header);

    area.removeFromTop(6);
    auto fileRow = area.removeFromTop(26);
    selectFileBtn.setBounds(fileRow.removeFromLeft(125));
    fileRow.removeFromLeft(8);
    analyzeBtn.setBounds(fileRow.removeFromRight(105));
    fileRow.removeFromRight(8);
    fileLabel.setBounds(fileRow);

    area.removeFromTop(6);
    auto progRow = area.removeFromTop(20);
    progressBar.setBounds(progRow.removeFromLeft(220));
    progRow.removeFromLeft(10);
    stateLabel.setBounds(progRow);

    area.removeFromTop(8);
    auto ctrl1 = area.removeFromTop(24);
    sepCombo.setBounds(ctrl1.removeFromLeft(95));
    ctrl1.removeFromLeft(6);
    detCombo.setBounds(ctrl1.removeFromLeft(95));
    ctrl1.removeFromLeft(6);
    bpmInput.setBounds(ctrl1.removeFromLeft(80));
    ctrl1.removeFromLeft(6);
    tsCombo.setBounds(ctrl1.removeFromLeft(65));
    ctrl1.removeFromLeft(6);
    subdivCombo.setBounds(ctrl1.removeFromLeft(78));
    ctrl1.removeFromLeft(6);
    strengthCombo.setBounds(ctrl1.removeFromLeft(68));
    ctrl1.removeFromLeft(6);
    requantizeBtn.setBounds(ctrl1);

    area.removeFromTop(6);
    auto ctrl2 = area.removeFromTop(24);
    modeCombo.setBounds(ctrl2.removeFromLeft(130));
    ctrl2.removeFromLeft(8);
    ghostToggle.setBounds(ctrl2.removeFromLeft(105));
    loopToggle.setBounds(ctrl2.removeFromLeft(120));
    previewToggle.setBounds(ctrl2.removeFromLeft(130));

    area.removeFromTop(6);
    statsLabel.setBounds(area.removeFromTop(20));

    area.removeFromTop(6);
    auto bottom = area.removeFromBottom(32);
    dragMidiHandle.setBounds(bottom.removeFromLeft(240));
    bottom.removeFromLeft(8);
    exportBtn.setBounds(bottom.removeFromLeft(120));
    bottom.removeFromLeft(8);
    reviewBtn.setBounds(bottom.removeFromLeft(130));

    area.removeFromBottom(8);
    gridPreview.setBounds(area);
}

