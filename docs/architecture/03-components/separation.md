# Separation — `app/separation/`

Read this if you are changing vocal removal, or anything that crosses the sidecar
process boundary.

**Prerequisites:** [Components](README.md) ·
[Threading](../cross-cutting/threading.md).

---

## Responsibility

Produce an **instrumental** — the same recording without vocals — for a library
track, by running an AI separation model in a **different Python interpreter**,
and install the result at `bt/<shard>/<ID>.opus`.

---

## Why a separate process

> Kroma cannot do this in-process. PyTorch publishes no wheels for the Python
> this app runs on, and even where it does, the right build depends on the user's
> accelerator — a CUDA wheel, a ROCm wheel and a CPU wheel are three different
> downloads of very different sizes. Pinning one would be wrong for most people.

So separation is delegated to an interpreter the user owns and configures, the
same arrangement Kroma already has with ffmpeg: not a Python package,
resolved at call time, and **absent simply means this one feature is unavailable
rather than the app being broken.**

See [ADR 0003](../decisions/0003-separation-runs-in-a-sidecar.md).

---

## What it owns

```mermaid
flowchart TB
  vm["BackingTrackViewModel<br/><i>a queue of jobs, one at a time</i>"]

  subgraph pkg["app/separation/ — Kroma's side"]
    workers["workers.py<br/><i>DeviceProbeWorker, SeparationWorker</i>"]
    runner["runner.py<br/><i>SeparationRunner — no Qt</i>"]
    models["models.py<br/><i>what is installed in .data/models/</i>"]
    encode["encode.py<br/><i>ffmpeg either side</i>"]
  end

  subgraph child["The user's interpreter — a different process"]
    sidecar["sidecar/separate.py<br/><i>imports nothing from app</i>"]
    backends(["audio-separator · MSST"])
  end

  ckpt[("&lt;vault&gt;/.data/models/<br/><i>.ckpt + .yaml</i>")]
  wav(["WAV, in a temp dir"])
  bt[("bt/&lt;shard&gt;/&lt;ID&gt;.opus")]

  vm --> workers --> runner
  runner --> encode --> wav
  runner -->|"spawn, read stdout line by line"| sidecar
  sidecar --> backends
  models --> ckpt
  sidecar -.reads.-> ckpt
  runner --> bt
```

| Module | Owns |
|---|---|
| `models.py` | Which checkpoints in `.data/models/` are usable, and importing new ones |
| `runner.py` | Spawning the sidecar, parsing its output, cancellation. **No Qt**, so it is testable without an event loop |
| `encode.py` | ffmpeg on either side of the model |
| `workers.py` | The two `QThread` workers |
| `sidecar/separate.py` | The script that runs **over there** |

---

## The protocol

One line-oriented vocabulary on stdout, so the caller never has to parse a third
party's log formatting:

| Line | Meaning |
|---|---|
| `KROMA_DEVICES cuda,cpu` | the accelerators this environment can use |
| `KROMA_BACKEND msst` | the separation code found there, if any |
| `KROMA_BACKEND_ERROR <text>` | why there is none — **not fatal to a probe** |
| `KROMA_STAGE <text>` | human-readable phase, for the UI |
| `KROMA_PROGRESS <0-100>` | progress within the current file |
| `KROMA_OUTPUT <path>` | absolute path to the instrumental that was written |
| `KROMA_ERROR <text>` | fatal; the process exits non-zero after this |

Anything else printed there — and **everything on stderr, which is where the
model libraries do their logging** — is captured and logged by the caller, never
parsed. `STDERR_LINES_KEPT` bounds how much is retained for a failure report.

`sidecar/separate.py` **imports nothing from `app` and nothing Kroma ships** —
only the standard library and whatever the user installed alongside their PyTorch
build. It is executed as a *file path*, not imported. `sidecar/__init__.py`
exists only so tooling that walks packages carries the directory along, and
`kroma-player.spec` additionally ships the script as a data file, because a
frozen build has no source tree to point the child interpreter at.

---

## Two backends

There is no one way to run a separation model, so the sidecar supports the two
that people actually have:

**`audio-separator`** — the pip package. Installing it is one command, and it
owns model loading end to end.

**`msst`** — a source checkout of ZFTurbo's *Music-Source-Separation-Training*,
the repository the RoFormer instrumental checkpoints are trained and released
with. It is not on PyPI, so it is used by pointing at a directory rather than by
importing a package name.

The second exists because the first cannot always be installed:

> PyTorch built for ROCm, or for a CUDA version, comes from a vendor index, and
> letting pip resolve `audio-separator`'s dependency tree against that index is
> how a working GPU build turns into a CPU-only one. Someone in that position
> already has an MSST checkout, because that is what they used to get the model
> running in the first place, and asking them to risk their environment to use
> Kroma would be the wrong trade.

`choose_backend()` picks; `BACKEND_AUTO` prefers whichever is present. MSST is
located by `find_msst()`, which checks `KROMA_MSST_PATH` and then a short list of
conventional directory names.

---

## Models

Models live in `<vault>/.data/models/`. **Kroma neither downloads nor validates
them** — the user brings their own — so `models.py`'s whole job is to answer
"which files here are usable" honestly.

A usable model is a `.ckpt` checkpoint **with a `.yaml` config**. The checkpoint
is only weights; the YAML describes the architecture they belong to, and the two
are useless apart. Listing a lone `.ckpt` as selectable would just move the
failure to the middle of a long GPU job.

**Pairing does not require matching names**, because model releases in the wild
rarely oblige — `inst_gaboxFlowersV10.ckpt` ships next to `v10.yaml`, and MSST
configs are named after the architecture rather than the weights. So a same-named
config wins if there is one, and otherwise **a lone unclaimed config is adopted
by a lone unpaired checkpoint.** Only genuine ambiguity — several of each, none
matching — is refused, and then the reason says which file to rename.

`.data/models/` is machine-local support material rather than library content, so
a vault copied to another machine keeps its models — but backup includes them
only if the user ticks the box, since nothing there is regenerable from the
tracks and they are large.

---

## ffmpeg on either side

Separation happens on **WAV** — it is what the model libraries read and write —
but the library stores Opus, so a generated instrumental is decoded on the way in
and encoded on the way out.

The encode step is also where the **seamlessness guarantee** is enforced:

> A model returns however many samples its windowing happened to produce, which
> is usually the input length and occasionally a few milliseconds off. Rather
> than measure and hope, the output is padded with silence and then cut to the
> mix's exact duration, so it comes out the right length by construction.

That matters because `BackingTrackService.duration_matches()` refuses an
instrumental whose length differs from the mix by more than
`DURATION_TOLERANCE_SECONDS` (0.05 s) — the mid-playback toggle is only seamless
if the two files are the same length. `to_opus_exact()` makes that true by
construction rather than by luck.

---

## Threading and process lifecycle

```mermaid
sequenceDiagram
    participant VM as BackingTrackViewModel (main)
    participant W as SeparationWorker (QThread)
    participant R as SeparationRunner
    participant P as sidecar process

    VM->>W: start job for track 42
    W->>R: generate(...)
    R->>R: ffmpeg: opus → wav
    R->>P: spawn the user's python separate.py …
    loop while the process lives
        P-->>R: KROMA_STAGE / KROMA_PROGRESS
        R-->>W: callback
        W-->>VM: stage / progress (queued)
    end
    P-->>R: KROMA_OUTPUT <path>
    R->>R: ffmpeg: wav → opus, padded and cut to length
    R->>R: install into bt/
    W-->>VM: finished(42)  →  backing_track.added
    W-->>VM: done, then finished → on_stopped
```

**One job at a time, and that is not a simplification:** separation saturates
whichever device it runs on, so a second concurrent job would make both slower
and could exhaust GPU memory outright.

**Cancellation terminates the child process.** There is no finer boundary inside
a model inference, and the job is minutes long. `SeparationRunner` keeps the
process handle for exactly that — which is why the export worker, whose jobs are
seconds long, deliberately does *not* bother with the same bookkeeping.

**Shutdown is mandatory.** `persist_app_state()` calls
`BackingTrackViewModel.shutdown()` **before anything else**, because a separation
still running after the window closed would hold the GPU with nowhere to deliver
its output.

`DeviceProbeWorker` runs the sidecar with a probe flag and a
`PROBE_TIMEOUT_SECONDS` (120) ceiling — importing PyTorch and enumerating devices
is slow on a cold cache, and the answer is cached for the session.

---

## Invariants

| Invariant | Enforced by | Breaks how |
|---|---|---|
| The sidecar imports nothing from `app` | Convention, stated in its docstring | It stops running under a foreign interpreter |
| Everything the caller parses is a `KROMA_*` line | The protocol | A model library's log line is mistaken for output |
| A `.ckpt` without a config is not selectable | `usable_models()` | The failure moves to the middle of a long GPU job |
| The instrumental is exactly the mix's length | `to_opus_exact()` | The mid-playback toggle jumps, or the file is refused |
| One job at a time | `BackingTrackViewModel._pump()` | Both jobs slower; possibly out of GPU memory |
| The child is stopped at shutdown | `persist_app_state()` | An orphan process holding the GPU |
| `runner.py` imports no Qt | Convention | It stops being testable without an event loop |

---

## Where to change what

| I want to… | Do this |
|---|---|
| Add a third backend | A branch in `choose_backend()` and a `run_*` function in `app/separation/sidecar/separate.py`. Nothing on Kroma's side changes — the protocol is the seam |
| Add a protocol line | Define it in the sidecar's docstring, emit it with `say()`, and parse it in `SeparationRunner._drain()`. Unknown lines are already ignored, so old and new versions interoperate |
| Change how models are paired | `_pair()` and `config_for()` in `app/separation/models.py`. Keep "refuse only genuine ambiguity, and say which file to rename" |
| Change the output format | `to_opus_exact()` in `app/separation/encode.py`, and `BACKING_CATEGORY` in `app/utils/library_paths.py` if the location moves |
| Report a new device kind | `DEVICES` in `app/settings/backing_track.py`, and the probe branch in the sidecar |
| Run more than one at a time | Read the concurrency note above first. The answer is almost certainly no |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_separation_backend.py` | Backend detection, the protocol parse, model pairing, and the "no usable backend" report |
| `tests/test_instrumental_import.py` | The other route into `bt/` — importing a file — and duration matching |

The sidecar is exercised through `SeparationRunner` with a stub script rather
than a real model, so the suite needs no PyTorch and no GPU.
