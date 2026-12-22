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
