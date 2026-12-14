#include "EngineClient.h"

EngineClient::EngineClient(juce::String url)
    : juce::Thread("AIDrumEngineClient"), baseUrl(std::move(url))
{
    startThread();
}

EngineClient::~EngineClient()
{
    signalThreadShouldExit();
    wakeEvent.signal();
    stopThread(4000);
}

void EngineClient::setOnStateChanged(
    std::function<void(const EngineStatusSnapshot&, const std::vector<TranscribedMidiNote>&)> cb)
{
    const juce::ScopedLock sl(lock);
    onStateChanged = std::move(cb);
}

EngineStatusSnapshot EngineClient::getSnapshot() const
{
    const juce::ScopedLock sl(lock);
    return snapshot;
}

std::vector<TranscribedMidiNote> EngineClient::getNotes() const
{
    const juce::ScopedLock sl(lock);
    return notes;
}

void EngineClient::checkHealthAsync()
{
    {
        const juce::ScopedLock sl(lock);
        pendingTask = TaskType::Health;
    }
    wakeEvent.signal();
}

void EngineClient::startAnalysisAsync(const AnalysisSettings& settings)
{
    {
        const juce::ScopedLock sl(lock);
        pendingSettings = settings;
        pendingTask = TaskType::Analyze;
        snapshot.state = "loading_audio";
        snapshot.progress = 0.05;
        snapshot.message = "Submitting audio to Python engine...";
    }
    notifyListener();
    wakeEvent.signal();
}

void EngineClient::requantizeAsync(const AnalysisSettings& settings)
{
    {
        const juce::ScopedLock sl(lock);
        pendingSettings = settings;
        pendingTask = TaskType::Requantize;
    }
    wakeEvent.signal();
}

void EngineClient::exportMidiAsync(const juce::File& targetFile, const juce::String& mode)
{
    {
        const juce::ScopedLock sl(lock);
        pendingExportFile = targetFile;
        pendingExportMode = mode;
        pendingTask = TaskType::Export;
    }
    wakeEvent.signal();
}

juce::var EngineClient::httpJson(
    const juce::String& endpoint,
    const juce::String& method,
    const juce::var& body,
    int& statusCodeOut)
{
    statusCodeOut = 0;
    juce::URL url(baseUrl + endpoint);
    juce::String extraHeaders = "Content-Type: application/json\r\n";

    if (method == "POST" || method == "PUT")
        url = url.withPOSTData(juce::JSON::toString(body));

    auto options = juce::URL::InputStreamOptions(
                       method == "POST" ? juce::URL::ParameterHandling::inPostData
                                        : juce::URL::ParameterHandling::inAddress)
                       .withExtraHeaders(extraHeaders)
                       .withHttpRequestCmd(method)
                       .withConnectionTimeoutMs(8000)
                       .withStatusCode(&statusCodeOut);

    std::unique_ptr<juce::InputStream> stream(url.createInputStream(options));
    if (stream == nullptr)
        return {};

    const auto text = stream->readEntireStreamAsString();
    return juce::JSON::parse(text);
}

bool EngineClient::httpDownloadFile(
    const juce::String& endpoint,
    const juce::var& body,
    const juce::File& destFile)
{
    int statusCode = 0;
    juce::URL url = juce::URL(baseUrl + endpoint).withPOSTData(juce::JSON::toString(body));
    auto options = juce::URL::InputStreamOptions(juce::URL::ParameterHandling::inPostData)
                       .withExtraHeaders("Content-Type: application/json\r\n")
                       .withHttpRequestCmd("POST")
                       .withConnectionTimeoutMs(10000)
                       .withStatusCode(&statusCode);

    std::unique_ptr<juce::InputStream> stream(url.createInputStream(options));
    if (stream == nullptr || statusCode >= 400)
        return false;

    destFile.getParentDirectory().createDirectory();
    juce::FileOutputStream out(destFile);
    if (!out.openedOk())
        return false;

    out.writeFromInputStream(*stream, -1);
    out.flush();
    return destFile.existsAsFile() && destFile.getSize() > 0;
}

void EngineClient::fetchAbletonNotesAndTempMidi(const juce::String& jobId, const juce::String& mode)
{
    int status = 0;
    auto lomVar = httpJson("/api/jobs/" + jobId + "/ableton-notes?mode=" + mode, "GET", {}, status);
    if (status != 200 || !lomVar.isObject())
        return;

    std::vector<TranscribedMidiNote> parsedNotes;
    if (auto* tracksArr = lomVar["tracks"].getArray())
    {
        for (const auto& trk : *tracksArr)
        {
            if (auto* noteArr = trk["notes"].getArray())
            {
                for (const auto& n : *noteArr)
                {
                    TranscribedMidiNote item;
                    item.pitch = static_cast<int>(n["pitch"]);
                    item.startBeats = static_cast<double>(n["start_time"]);
                    item.durationBeats = static_cast<double>(n["duration"]);
                    item.velocity = static_cast<int>(n["velocity"]);
                    parsedNotes.push_back(item);
                }
            }
        }
    }

    // Export a temp .mid file so the user can immediately drag-and-drop it into Ableton Live Lite
    auto tempMid = juce::File::getSpecialLocation(juce::File::tempDirectory)
                       .getChildFile("AI_Drum_Transcriber_" + jobId + "_" + mode + ".mid");
    auto* exportBody = new juce::DynamicObject();
    exportBody->setProperty("mode", mode);
    const bool okMid = httpDownloadFile("/api/jobs/" + jobId + "/export", juce::var(exportBody), tempMid);

    {
        const juce::ScopedLock sl(lock);
        notes = std::move(parsedNotes);
        snapshot.estimatedBpm = static_cast<double>(lomVar["bpm"]);
        if (auto* ts = lomVar["time_signature"].getArray(); ts != nullptr && ts->size() == 2)
        {
            snapshot.timeSigNum = static_cast<int>((*ts)[0]);
            snapshot.timeSigDen = static_cast<int>((*ts)[1]);
        }
        snapshot.subdivision = lomVar["subdivision"].toString();
        snapshot.clipLengthBeats = juce::jmax(4.0, static_cast<double>(lomVar["clip_length_beats"]));
        snapshot.barCount = juce::jmax(1, static_cast<int>(std::round(snapshot.clipLengthBeats / juce::jmax(1, snapshot.timeSigNum))));
        snapshot.hitCount = static_cast<int>(notes.size());
        if (okMid)
            snapshot.exportedTempMidi = tempMid;
    }
}

void EngineClient::notifyListener()
{
    EngineStatusSnapshot snapCopy;
    std::vector<TranscribedMidiNote> notesCopy;
    std::function<void(const EngineStatusSnapshot&, const std::vector<TranscribedMidiNote>&)> cb;
    {
        const juce::ScopedLock sl(lock);
        snapCopy = snapshot;
        notesCopy = notes;
        cb = onStateChanged;
    }
    if (cb)
    {
        juce::MessageManager::callAsync([cb, snapCopy, notesCopy]() {
            cb(snapCopy, notesCopy);
        });
    }
}

void EngineClient::run()
{
    while (!threadShouldExit())
    {
        TaskType task = TaskType::None;
        AnalysisSettings cfg;
        juce::File expFile;
        juce::String expMode;
        juce::String activeJobId;

        {
            const juce::ScopedLock sl(lock);
            task = pendingTask;
            pendingTask = TaskType::None;
            cfg = pendingSettings;
            expFile = pendingExportFile;
            expMode = pendingExportMode;
            activeJobId = snapshot.jobId;
        }

        if (task == TaskType::None)
        {
            wakeEvent.wait(450);
            const juce::ScopedLock sl(lock);
            if (pendingTask == TaskType::None
                && snapshot.jobId.isNotEmpty()
                && snapshot.state != "completed"
                && snapshot.state != "error"
                && snapshot.state != "idle")
            {
                pendingTask = TaskType::Poll;
            }
            continue;
        }

        if (task == TaskType::Health)
        {
            int status = 0;
            auto res = httpJson("/health", "GET", {}, status);
            {
                const juce::ScopedLock sl(lock);
                snapshot.engineOnline = (status == 200 && res["status"].toString() == "ok");
                snapshot.cudaAvailable = static_cast<bool>(res["cuda_available"]);
                if (!snapshot.engineOnline)
                    snapshot.message = "Python engine offline (run engine on 127.0.0.1:8742)";
            }
            notifyListener();
        }
        else if (task == TaskType::Analyze)
        {
            auto* obj = new juce::DynamicObject();
            obj->setProperty("file_path", cfg.filePath);
            if (cfg.bpmOverride > 0.0)
                obj->setProperty("bpm", cfg.bpmOverride);
            juce::Array<juce::var> tsArr;
            tsArr.add(cfg.timeSigNum);
            tsArr.add(cfg.timeSigDen);
            obj->setProperty("time_signature", tsArr);
            obj->setProperty("subdivision", cfg.subdivision);
            obj->setProperty("quantization_strength", cfg.quantizationStrength);
            obj->setProperty("separation_backend", cfg.separationBackend);
            obj->setProperty("detection_backend", cfg.detectionBackend);
            obj->setProperty("detect_ghost_notes", cfg.detectGhostNotes);

            int status = 0;
            auto res = httpJson("/api/jobs/analyze", "POST", juce::var(obj), status);
            if (status == 200 && res["job_id"].toString().isNotEmpty())
            {
                {
                    const juce::ScopedLock sl(lock);
                    snapshot.engineOnline = true;
                    snapshot.jobId = res["job_id"].toString();
                    snapshot.state = res["state"].toString();
                    pendingTask = TaskType::Poll;
                }
                notifyListener();
            }
            else
            {
                const juce::ScopedLock sl(lock);
                snapshot.state = "error";
                snapshot.progress = 0.0;
                snapshot.message = res["detail"].toString().isNotEmpty()
                                       ? res["detail"].toString()
                                       : "Failed to reach Python engine on 127.0.0.1:8742";
                notifyListener();
            }
        }
        else if (task == TaskType::Poll && activeJobId.isNotEmpty())
        {
            int status = 0;
            auto res = httpJson("/api/jobs/" + activeJobId + "/status", "GET", {}, status);
            if (status == 200 && res.isObject())
            {
                const auto st = res["state"].toString();
                {
                    const juce::ScopedLock sl(lock);
                    snapshot.state = st;
                    snapshot.progress = static_cast<double>(res["progress"]);
                    snapshot.message = res["message"].toString();
                }
                if (st == "completed")
                    fetchAbletonNotesAndTempMidi(activeJobId, cfg.midiMode);
                notifyListener();
            }
            else
            {
                const juce::ScopedLock sl(lock);
                snapshot.state = "error";
                snapshot.message = "Lost connection while polling transcription job.";
                notifyListener();
            }
        }
        else if (task == TaskType::Requantize && activeJobId.isNotEmpty())
        {
            auto* obj = new juce::DynamicObject();
            if (cfg.bpmOverride > 0.0)
                obj->setProperty("bpm", cfg.bpmOverride);
            juce::Array<juce::var> tsArr;
            tsArr.add(cfg.timeSigNum);
            tsArr.add(cfg.timeSigDen);
            obj->setProperty("time_signature", tsArr);
            obj->setProperty("subdivision", cfg.subdivision);
            obj->setProperty("quantization_strength", cfg.quantizationStrength);

            int status = 0;
            httpJson("/api/jobs/" + activeJobId + "/requantize", "POST", juce::var(obj), status);
            if (status == 200)
            {
                fetchAbletonNotesAndTempMidi(activeJobId, cfg.midiMode);
                const juce::ScopedLock sl(lock);
                snapshot.message = "Re-quantised without re-analysing audio.";
            }
            notifyListener();
        }
        else if (task == TaskType::Export && activeJobId.isNotEmpty())
        {
            auto* obj = new juce::DynamicObject();
            obj->setProperty("mode", expMode);
            const bool ok = httpDownloadFile("/api/jobs/" + activeJobId + "/export", juce::var(obj), expFile);
            {
                const juce::ScopedLock sl(lock);
                snapshot.message = ok ? ("Exported MIDI: " + expFile.getFileName()) : "MIDI export failed.";
            }
            notifyListener();
        }
    }
}

