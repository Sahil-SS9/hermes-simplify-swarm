# Concurrency Fix Patterns

Common patterns for fixing concurrency issues surfaced by the Correctness agent.
Each pattern includes the problem, the fix, and a concrete example from real swarms.

---

## Pattern 1: Extract-Under-Lock, Process-Outside, Write-Under-Lock

**When to use:** A hot path (e.g., audio packet handler) reads and mutates shared state
from thread A, while a polling thread B reads the same state under a lock. The hot path
can't hold the lock during CPU-bound work.

**Problem (Python threading):**
```python
# Thread A: socket reader — processes audio packets
def _vad_gate(self, ssrc, pcm_bytes):
    with self._lock:
        self._vad_buf[ssrc].extend(data)  # OK: under lock

    while len(self._vad_buf[ssrc]) >= 960:      # reading outside lock — RACE
        frame = self._vad_buf[ssrc][:960]        # reading outside lock — RACE
        del self._vad_buf[ssrc][:960]            # mutating outside lock — RACE
        speech = vad.feed(frame)                 # CPU-bound, can't lock
        if speech:
            self._last_speech_time[ssrc] = now   # writing outside lock — RACE

# Thread B: polling loop
def check_silence(self):
    with self._lock:
        last = self._last_speech_time.get(ssrc)  # reads under lock
```

**Fix:** Extract the shared mutable data under lock into a local copy, process the
copy outside the lock, then write results back under lock.

```python
def _vad_gate(self, ssrc, pcm_bytes):
    # Step 1: extract frames under lock
    frames: list[bytes] = []
    with self._lock:
        self._vad_buf[ssrc].extend(data)
        while len(self._vad_buf[ssrc]) >= 960:
            frames.append(bytes(self._vad_buf[ssrc][:960]))
            del self._vad_buf[ssrc][:960]

    # Step 2: process outside lock (CPU-bound VAD inference)
    for frame_bytes in frames:
        frame = np.frombuffer(frame_bytes, dtype=np.int16)
        speech = vad.feed(frame)
        if speech:
            # Step 3: write result under lock
            with self._lock:
                self._last_speech_time[ssrc] = now

    if vad.is_speech():
        with self._lock:
            self._buffers[ssrc].extend(pcm_bytes)
```

**Key insight:** `frames` is a local list — no other thread can see it. The shared
state (`_vad_buf`, `_last_speech_time`, `_buffers`) is only touched under `self._lock`.

**Pitfall:** If the extracted data is very large, copying it under lock increases
lock hold time. In audio pipelines, each frame is 960 bytes and there are at most
~3 frames per 20ms Opus packet — negligible.

---

## Pattern 2: Read-Copy-Update for Dict/List State

**When to use:** A polling thread iterates over a shared collection while a hot
thread inserts/removes items. The polling thread needs a stable snapshot.

**Problem:**
```python
# Thread A: hot path
with self._lock:
    self._buffers[ssrc] = new_data

# Thread B: polling
with self._lock:
    for ssrc in self._buffers.keys():  # RuntimeError if dict mutates during iteration
        ...
```

**Fix:** Take a snapshot of keys under lock, iterate the snapshot outside.

```python
# Thread B: polling
with self._lock:
    ssrc_list = list(self._buffers.keys())  # snapshot — stable list
for ssrc in ssrc_list:
    with self._lock:
        buf = self._buffers[ssrc]
    ...  # process buf outside lock
```

**Already a common pattern.** The Correctness agent should flag cases where iteration
happens directly on the shared collection without snapshotting.

---

## Pattern 3: Degradation Fallback (Fail-Open)

**When to use:** A component (VAD, STT, model) can fail intermittently. Hard-failing
loses data. The system should degrade to a pass-through / simpler path instead.

**Problem (Python):**
```python
def _infer_frame(self, frame):
    try:
        return self._sess.run(...)[0]
    except Exception:
        return 0.0  # silently returns non-speech — loses audio
```

**Fix:** Track consecutive errors. After N failures, degrade to pass-through mode.
On success, reset the counter.

```python
MAX_CONSECUTIVE_ERRORS = 5

def _reset_state(self):
    self._degraded = False
    self._error_streak = 0

def _infer_frame(self, frame):
    try:
        result = self._sess.run(...)[0]
        self._error_streak = 0  # reset on success
        return result
    except Exception as exc:
        self._error_streak += 1
        if self._error_streak >= MAX_CONSECUTIVE_ERRORS and not self._degraded:
            logger.warning("Degraded after %d errors; pass-through mode. Last: %s",
                           self._error_streak, exc)
            self._degraded = True
        return 0.0  # individual frame still returns 0.0

def is_speech(self):
    return True if self._degraded else self._is_speech
```

**Why pass-through (True) and not fail-closed (False):** In a voice pipeline, a VAD
that always says "no speech" silently drops ALL audio. A VAD that always says "speech"
falls through to the original threshold-based silence detection — slightly noisier
but doesn't lose utterances. Fail-open is the correct degradation for this domain.

**Counter reset on success:** If the model recovers (transient GPU OOM, network blip),
the streak resets and `_degraded` stays False. Only persistent errors trigger degradation.

---

## When to Apply Which Pattern

| Symptom | Pattern |
|---------|---------|
| Shared collection mutated in one thread, iterated in another | Read-Copy-Update (#2) |
| Shared field written outside lock, read under lock | Extract-Under-Lock (#1) |
| Component fails intermittently, hard-fail loses data | Degradation Fallback (#3) |
| CPU-bound work inside a lock that another thread needs | Extract-Under-Lock (#1) |
