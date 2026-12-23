# Voice interviews

You can answer out loud: the question is read aloud, you answer at the microphone, and your answer is transcribed and evaluated like a typed one. Choose **Answers: Voice** when you start an interview, or switch **Voice on/off** during it.

```
Browser                                   API                          Agents (unchanged)
question ──speechSynthesis──> 🔊
🎤 MediaRecorder ──audio/webm──> POST /interviews/{id}/transcribe
                                  └─ faster-whisper (local, CPU)
text in the answer box  <──────── {text, language, duration}
you check / fix it ─────────────> POST /interviews/{id}/answers ──> Evaluator → Coach → Interviewer
```

## Design choices

- **The agents are unchanged.** A voice answer becomes text, so the Evaluator, the Coach, the follow-ups, the reports and the learning system work as before. The evaluation judges **content** only. Delivery (pace, pauses, filler words) would need a separate evaluation and is deliberately left out, so the two are not mixed.
- **The transcript is reviewed before sending.** `/transcribe` returns the text without submitting it. If Whisper mishears a word, the candidate fixes it, so the Evaluator never scores a transcription error. You can also record in several parts ("Record more").
- **Speech-to-text runs locally:** [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (Whisper on CTranslate2, int8 on CPU). There is no cloud API and no cost. The audio is transcribed in memory and **never stored**.
- **Whisper gets the interview's language and the question** (`initial_prompt`). The question gives it the vocabulary to expect (B-tree, EXPLAIN…).
- **Text-to-speech uses the browser's own speech synthesis**, with a voice of the interview's language (English or French). It needs no server or model and has no delay. Server-side TTS (Piper, Kokoro) would sound better and the same on every device; it is a possible next step.
- **Limits:** 10 MB, 5 minutes per answer (the recording stops itself). Audio formats are those browsers record (`audio/webm`, `audio/mp4` for Safari, `video/webm`). An empty recording or silence gets a clear error.

## Choosing the Whisper model

Measured on the same 12-second answer (CPU, int8):

| Model | Transcription | Time |
|---|---|---|
| base | "…but it slows down **rights**…" | 0.9 s |
| **small** | "…but it slows down **writes**…" (no error) | 2.2 s |

A wrong word changes what the Evaluator reads, so **small** is the default (`WHISPER_MODEL` to change it). The model downloads once (about 480 MB) and loads on the first transcription, in a few seconds.

Note: faster-whisper 1.2 passes an argument that PyAV 14+ removed, so PyAV is pinned to 13.

## Tested

- `tests/test_voice.py`:
  - the endpoint, with a fake transcriber (language and question passed to Whisper, nothing submitted, browser formats accepted, bad uploads and silence rejected, ownership, a running interview only);
  - the Whisper wrapper, with a stub model (segments joined, duration limit, unreadable audio).
- **Live, in the browser:** a spoken answer (generated with Windows speech synthesis) replaced the microphone.
  - It was recorded by MediaRecorder as webm/opus, uploaded and transcribed by Whisper small **word for word**.
  - It was then evaluated (2.75/5), coached, and followed up.
  - Voice mode sent the question, then "feedback + follow-up question", to speech synthesis with the English voice.
- That test found a Coach habit that sounds bad read aloud: "Here are some tips to improve your answer: \`tips\`". The text cleanup now removes echoed field names.

## The video room (Phase 16)

`/interviews/{id}/room` turns a voice interview into a video call. Choose **Video** on the new interview form, or open the room from an interview in progress.

```
recruiter reads the question (speechSynthesis, awaited)
  → recording starts by itself, with live captions
  → stops after 2.5 s of silence (or "I'm done answering", or the time limit)
  → Whisper transcript shown, sent after 4 s (8 s without captions) unless you Edit or Record again
  → Evaluator + Coach → the recruiter reads the feedback, while the next question is prepared
```

Design choices:

- **A drawn recruiter, not a fake human.** An SVG avatar with speaking, listening and thinking states. Nobody should think a person is on the call, and a drawing avoids the uncanny valley.
- **The camera is only a mirror.** The video stays in the browser: only the audio track of each answer is sent, to be transcribed, and it is not stored. "Record myself" saves the whole call (video and audio) as a local download, `my-interview.webm`, to rewatch.
- **Silence detection in the browser.** An `AnalyserNode` measures the volume every 50 ms. Recording ends once the candidate has spoken for 0.5 s in total (voiced time adds up, because speech dips between syllables), followed by 2.5 s of quiet. It runs on a timer, not `requestAnimationFrame`, which stops when the tab is in the background.
- **A short review, not none.** Whisper mishears names and terms, so the transcript waits a few seconds before it is sent, and Edit stops the countdown. "Record again" replaces the answer (`?replace=true`), including its delivery measures.

## The live conversation (Phase 18)

The room talks to the API over a WebSocket, `/interviews/{id}/live` (protocol: [`interviews/live.py`](../backend/src/dojo/modules/interviews/live.py)).

```
Browser                                       API
AudioWorklet: 16 kHz PCM, 100 ms chunks ──>   Whisper "base" re-reads the recent audio
captions, corrected as you speak        <──   (one pass at a time, about one per second)
silence, "stop"                         ──>   Whisper "small" reads the whole answer
transcript to check                     <──
answer                                  ──>   LangGraph, streamed node by node
feedback, read aloud at once            <──     Evaluator → Coach
next question                           <──     Interviewer
```

Design choices:

- **Two models, two jobs.** Whisper is not a streaming model, so captions re-read a window of audio. The fast model writes them and the accurate one writes the text that is evaluated. On the test recording, the captions said "slows down **rights**" and the final transcript "slows down **writes**".
- **A caption pass has a bounded cost.** Past 15 s, finished segments are frozen and leave the window, so minute four costs the same as second ten.
- **Live is an enhancement, REST is the base.** The browser keeps its own recording. If the connection drops mid-answer, that recording is uploaded; if it drops while the agents work, the answer is still saved and the room picks up the result. An end-to-end test cuts the connection to prove it.
- **Same service, same rules.** The socket calls the same `InterviewService` as the REST routes. Realistic and timed modes send the progress steps without the feedback, so nothing hidden leaks.
- **The token goes in the first message, not the URL,** because URLs end up in access logs.
- **Short database sessions,** one per operation: a connection open for half an hour must not hold a database connection.

Measured with the real models, on a laptop (16 threads, qwen2.5:7b on the GPU), with a 12 s answer streamed at normal speed:

| Step | Time |
|---|---|
| First caption | 2.5 s after starting to speak, then about one update per second |
| Final transcript, after the end | 3.8 s (6.4 s with the LLM loaded on the same machine) |
| Evaluator done, after sending | 16 s |
| Coach feedback, read aloud | 32 s |
| Next question ready | 37 s, usually while the feedback is still being read |

So the conversation is live, but the agents are not instant: a local 7B model writing the evaluation, then the feedback, is most of the wait. Streaming saves the last step only. A faster model or GPU would shorten the rest without changing the code. These times also move a lot with the laptop's power and temperature: on another day the same steps took about half as long.

### Not waiting for hidden feedback

Realistic and timed modes hide the feedback until the end, so making the candidate wait for it was pure loss. There, the Coach now runs after the next question was sent, while the candidate answers. Measured on 6 answers per mode, on that faster day:

| Mode | Wait for the next question (mean, range) |
|---|---|
| Practice: Evaluator → **Coach** → Interviewer | 16.7 s (14.7 to 18.0) |
| Realistic, timed: Evaluator → Interviewer, then the Coach | 12.9 s (9.7 to 19.9) |

The gain is the Coach's own time, 5 to 6 s; the spread comes from the length of what the model writes.

That measurement also caught the worst wait of all: the Coach once repeated the word "tips" until its token limit, 127 s, and returned broken JSON. The length limits are now in the JSON schema, which Ollama enforces while generating, so the text is always closed and valid. On a small sample, 1 call in 8 failed with the previous prompt, and 0 in 16 with the new prompt and limits. And if the Coach fails anyway, the interview goes on and the feedback is written later.

Not included: interrupting the recruiter by voice. The browser's echo cancellation does not reliably remove its own speech synthesis, so the recruiter could interrupt itself. "Answer now" does it with a click.

## How you spoke (delivery metrics)

Whisper gives a timestamp for each word (`word_timestamps=True`). [`ai/delivery.py`](../backend/src/dojo/ai/delivery.py) turns them into numbers, in code:

| Measure | How |
|---|---|
| Pace | words ÷ speaking time (first word to last), in words per minute. Not computed under 3 s |
| Long pauses | gaps of 2 s or more between two words |
| Filler words | "um", "uh", "you know", "basically"… / "euh", "du coup", "en fait"… (two-word phrases first) |

Each turn stores its counts (JSONB). Recordings of the same answer add up, and the report sums them over the interview and turns them into observations written in code ("You spoke fast (173 words per minute)…"). The section sits apart from the scores: how you say it never changes what the Evaluator thinks of what you said.

Two limits, also stated on the report page:

- Whisper cleans up hesitations, so the filler count is a **minimum**.
- **No emotion, stress or personality detection.** Inferring emotions from faces or voices is unreliable and, in hiring and education, banned by the EU AI Act (article 5). The room measures what was said and when, nothing about the face.
