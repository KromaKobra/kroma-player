#include <QAudioDevice>
#include <QAudioOutput>
#include <QMediaPlayer>
#include <QMetaEnum>
#include <QPluginLoader>
#include <QVariantAnimation>

#include <algorithm>
#include <optional>
#include <utility>

namespace {
constexpr int fadeMs = 150;

struct Deck {
    QAudioOutput output;
    QMediaPlayer player;
    bool backing = false;
    std::optional<qint64> pendingSeek;

    void reset()
    {
        pendingSeek.reset();
        backing = false;
        player.stop();
        player.setSource({});
    }
};
} // namespace

// Both players live on the Qt application thread. Only events from the audible
// deck cross into Python. The second player pre-rolls the other variant muted.
class PlaybackController final : public QObject {
    Q_OBJECT

public:
    explicit PlaybackController(QObject *parent) : QObject(parent)
    {
        for (auto &deck : decks) {
            deck.output.setParent(this);
            deck.player.setParent(this);
            deck.player.setAudioOutput(&deck.output);
            connect(&deck.player, &QMediaPlayer::positionChanged, this, [this, &deck](qint64 ms) {
                if (&deck == active)
                    emit positionChanged(ms / 1000.0);
            });
            connect(&deck.player, &QMediaPlayer::playbackStateChanged, this,
                    [this, &deck](auto state) { stateChanged(deck, state); });
            connect(&deck.player, &QMediaPlayer::mediaStatusChanged, this,
                    [this, &deck](auto status) { statusChanged(deck, status); });
            connect(&deck.player, &QMediaPlayer::errorOccurred, this,
                    [this, &deck](auto error, const QString &) { reportError(deck, error); });
        }
        fade.setDuration(fadeMs);
        fade.setStartValue(0.0);
        fade.setEndValue(1.0);
        connect(&fade, &QVariantAnimation::valueChanged, this, [this](const QVariant &value) {
            applyLevels(value.toDouble());
        });
        connect(&fade, &QVariantAnimation::finished, this, &PlaybackController::finishFade);
    }

signals:
    void positionChanged(double seconds);
    void playbackStateChanged(bool playing);
    void trackFinished();
    void playbackError(const QString &name);

public slots:
    QObject *player() const { return &active->player; }
    bool isBacking() const { return active->backing; }
    bool isPlaying() const { return active->player.isPlaying(); }
    double position() const { return active->player.position() / 1000.0; }

    void load(const QString &path, bool backing, double gain)
    {
        discardIncoming();
        active->pendingSeek.reset();
        active->backing = backing;
        trackGain = gain;
        loaded = true;
        errorReported = false;
        applyLevels();
        active->player.setSource(QUrl::fromLocalFile(path));
    }

    void switchVariant(const QString &path, bool backing)
    {
        if (!loaded)
            return;
        // A second toggle can reverse a request even before loading finishes.
        if (backing == active->backing) {
            discardIncoming();
            return;
        }
        if (transition != Transition::None)
            return;

        const auto ms = active->pendingSeek.value_or(active->player.position());
        if (!isPlaying()) {
            active->backing = backing;
            active->pendingSeek = ms;
            applyLevels();
            active->player.setSource(QUrl::fromLocalFile(path));
            return;
        }
        transition = Transition::Loading;
        idle->backing = backing;
        idle->output.setVolume(0);
        idle->pendingSeek = ms;
        idle->player.setSource(QUrl::fromLocalFile(path));
    }

    void play() { active->player.play(); }

    void pause()
    {
        finishFade();
        active->player.pause();
    }

    void stop()
    {
        finishFade();
        discardIncoming();
        active->pendingSeek.reset();
        active->player.stop();
    }

    void clear()
    {
        loaded = false;
        discardIncoming();
        active->reset();
        applyLevels();
    }

    void seek(double seconds)
    {
        finishFade();
        const auto ms = static_cast<qint64>(seconds * 1000);
        if (active->pendingSeek || active->player.mediaStatus() == QMediaPlayer::LoadingMedia)
            active->pendingSeek = ms;
        else
            active->player.setPosition(ms);
    }

    void setVolume(double value)
    {
        volume = std::clamp(value, 0.0, 1.0);
        applyLevels();
    }

    void setBackingGain(double value) { backingGain = value; applyLevels(); }
    void setTrackGain(double value) { trackGain = value; applyLevels(); }

    bool setDevice(const QAudioDevice &target)
    {
        finishFade();
        bool changed = false;
        for (auto &deck : decks) {
            if (deck.output.device().id() != target.id()) {
                deck.output.setDevice(target);
                changed = true;
            }
        }
        applyLevels();
        return changed;
    }

private:
    enum class Transition { None, Loading, Fading };
    Transition transition = Transition::None;
    Deck decks[2];
    Deck *active = &decks[0];
    Deck *idle = &decks[1];
    QVariantAnimation fade;
    bool loaded = false;
    bool errorReported = false;
    double volume = 1;
    double backingGain = 1;
    double trackGain = 1;

    double level(const Deck &deck) const
    {
        return std::clamp(volume * trackGain * (deck.backing ? backingGain : 1.0), 0.0, 1.0);
    }

    void applyLevels()
    {
        applyLevels(transition == Transition::Fading ? fade.currentValue().toDouble() : 0.0);
    }

    void applyLevels(double progress)
    {
        active->output.setVolume(float(level(*active) * (1 - progress)));
        idle->output.setVolume(float(level(*idle) * progress));
    }

    void discardIncoming()
    {
        if (transition == Transition::None)
            return;
        transition = Transition::None;
        fade.stop();
        idle->reset();
        applyLevels();
    }

    void finishFade()
    {
        if (transition != Transition::Fading)
            return;
        // Flip first so the outgoing player's stop cannot pause the UI.
        std::swap(active, idle);
        discardIncoming();
    }

    void stateChanged(Deck &deck, QMediaPlayer::PlaybackState state)
    {
        const bool playing = state == QMediaPlayer::PlayingState;
        if (&deck == active) {
            if (transition != Transition::Fading)
                emit playbackStateChanged(playing);
        } else if (playing && transition == Transition::Loading) {
            // Decode took time. Align once more before raising the level.
            deck.player.setPosition(active->player.position());
            transition = Transition::Fading;
            fade.start();
        }
    }

    void reportError(Deck &deck, QMediaPlayer::Error error)
    {
        if (!loaded || error == QMediaPlayer::NoError)
            return;
        if (&deck != active) {
            discardIncoming();
        } else if (!errorReported) {
            errorReported = true;
            emit playbackError(QMetaEnum::fromType<QMediaPlayer::Error>().valueToKey(error));
        }
    }

    void statusChanged(Deck &deck, QMediaPlayer::MediaStatus status)
    {
        if (status == QMediaPlayer::InvalidMedia) {
            reportError(deck, QMediaPlayer::FormatError);
        } else if (status == QMediaPlayer::EndOfMedia) {
            if (&deck == active && transition == Transition::Fading)
                return; // The replacement is still playing.
            if (&deck == idle) {
                if (transition != Transition::Fading)
                    return;
                finishFade();
                emit playbackStateChanged(false);
            }
            discardIncoming();
            if (loaded)
                emit trackFinished();
        } else if (deck.pendingSeek && (status == QMediaPlayer::LoadedMedia ||
                                       status == QMediaPlayer::BufferedMedia)) {
            // setPosition can synchronously cause another status change.
            const auto ms = *deck.pendingSeek;
            deck.pendingSeek.reset();
            if (&deck == idle && transition == Transition::Loading) {
                if (!isPlaying()) {
                    // Pause during pre-roll. Keep the chosen variant paused.
                    deck.player.setPosition(active->player.position());
                    std::swap(active, idle);
                    discardIncoming();
                    return;
                }
                deck.player.setPosition(ms);
                deck.player.play();
            } else {
                deck.player.setPosition(ms);
            }
        }
    }
};

// Qt loads one factory per process. Parenting each controller to its Python
// adapter gives each service registry independent players and a bounded lifetime.
class PlaybackPlugin final : public QObject {
    Q_OBJECT
    Q_PLUGIN_METADATA(IID "org.kromakobra.Playback/1.0")
public slots:
    QObject *create(QObject *parent) { return new PlaybackController(parent); }
};

#include "playback.moc"
