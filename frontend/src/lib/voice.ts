"use client";

// Voice interviews, browser side:
// - questions are read aloud with the browser's own speech synthesis (no server, no model);
// - answers are recorded with MediaRecorder, then transcribed by the API (Whisper).

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

import type { Language } from "./types";

const VOICE_KEY = "dojo:voice";
export const MAX_RECORDING_SECONDS = 300; // the API refuses longer answers
const SPEECH_LANG: Record<Language, string> = { en: "en-US", fr: "fr-FR" };

// Browser-only values read during render: false on the server, the real value in the browser.
const noSubscription = () => () => {};
function useBrowserValue(read: () => boolean): boolean {
  return useSyncExternalStore(noSubscription, read, () => false);
}

const PREFERENCE_EVENT = "dojo:voice-change";

function subscribePreference(onChange: () => void) {
  window.addEventListener(PREFERENCE_EVENT, onChange);
  window.addEventListener("storage", onChange); // another tab
  return () => {
    window.removeEventListener(PREFERENCE_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function setVoicePreference(on: boolean) {
  localStorage.setItem(VOICE_KEY, on ? "1" : "0");
  window.dispatchEvent(new Event(PREFERENCE_EVENT));
}

/** Voice mode on or off, remembered on this device. */
export function useVoicePreference(): [boolean, (on: boolean) => void] {
  const on = useSyncExternalStore(
    subscribePreference,
    () => localStorage.getItem(VOICE_KEY) === "1",
    () => false,
  );
  return [on, setVoicePreference];
}

/** Reads text aloud in the interview's language. */
export function useSpeech(language: Language) {
  const supported = useBrowserValue(() => "speechSynthesis" in window);
  const [speaking, setSpeaking] = useState(false);
  const finishSpeaking = useRef<(() => void) | null>(null);

  useEffect(() => {
    return () => {
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    };
  }, []);

  /** Resolves when the text has been read (or at once if speech isn't available). */
  const speak = useCallback(
    (text: string): Promise<void> => {
      if (!("speechSynthesis" in window)) return Promise.resolve();
      const synth = window.speechSynthesis;
      synth.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = SPEECH_LANG[language];
      // Prefer a voice of the right language: the default one may read French with an English accent.
      const voice = synth.getVoices().find((v) => v.lang.toLowerCase().startsWith(language));
      if (voice) utterance.voice = voice;
      utterance.rate = 0.95;
      return new Promise((resolve) => {
        // Some browsers never fire "end" (a voice fails to load): don't block the interview.
        const safety = setTimeout(finish, 2000 + text.length * 90);
        finishSpeaking.current = finish;
        function finish() {
          clearTimeout(safety);
          setSpeaking(false);
          resolve();
        }
        utterance.onstart = () => setSpeaking(true);
        utterance.onend = utterance.onerror = finish;
        synth.speak(utterance);
      });
    },
    [language],
  );

  /** Cut the voice short: the pending speak() resolves at once. */
  const stop = useCallback(() => {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    finishSpeaking.current?.();
    setSpeaking(false);
  }, []);

  return { supported, speaking, speak, stop };
}

export type RecorderState = "idle" | "recording";

export type RecordOptions = {
  /** An open microphone stream to record (kept open after the recording). */
  stream?: MediaStream;
  /** Called once the candidate has spoken and then stayed silent for `silenceMs`. */
  onSilence?: () => void;
  silenceMs?: number;
};

const SPEECH_LEVEL = 0.035; // RMS above this counts as speech (after noise suppression)
const MIN_SPEECH_MS = 500; // of voiced frames in total: ignores a cough or a click

/** Records the microphone. stop() resolves with the recording. */
export function useRecorder() {
  const supported = useBrowserValue(() => !!navigator.mediaDevices?.getUserMedia && "MediaRecorder" in window);
  const [state, setState] = useState<RecorderState>("idle");
  const [seconds, setSeconds] = useState(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const done = useRef<((blob: Blob) => void) | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const [level, setLevel] = useState(0); // 0..1, for a microphone meter
  const vad = useRef<{ ctx: AudioContext; timer: ReturnType<typeof setInterval> } | null>(null);
  const ownStream = useRef(false);

  const stopVad = useCallback(() => {
    if (!vad.current) return;
    clearInterval(vad.current.timer);
    vad.current.ctx.close();
    vad.current = null;
    setLevel(0);
  }, []);

  useEffect(() => {
    return () => {
      if (timer.current) clearInterval(timer.current);
      stopVad();
      if (ownStream.current) recorder.current?.stream.getTracks().forEach((t) => t.stop());
    };
  }, [stopVad]);

  /** Voice activity detection: the volume of the stream, every 50 ms.
   * (A timer, not requestAnimationFrame: that one stops when the tab is in the background.) */
  const watchSilence = useCallback(
    (stream: MediaStream, onSilence?: () => void, silenceMs = 2500) => {
      const ctx = new AudioContext();
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 1024;
      ctx.createMediaStreamSource(stream).connect(analyser);
      const samples = new Float32Array(analyser.fftSize);
      // Speech is choppy (the volume drops between syllables): count voiced time in total.
      let voicedMs = 0;
      let last = performance.now();
      let quietSince = last;
      const tick = () => {
        analyser.getFloatTimeDomainData(samples);
        const rms = Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length);
        setLevel(Math.min(1, rms / 0.15));
        const now = performance.now();
        if (rms > SPEECH_LEVEL) {
          voicedMs += now - last;
          quietSince = now;
        } else {
          if (voicedMs > MIN_SPEECH_MS && onSilence && now - quietSince > silenceMs) {
            if (vad.current) clearInterval(vad.current.timer);
            onSilence(); // once
          }
        }
        last = now;
      };
      vad.current = { ctx, timer: setInterval(tick, 50) };
    },
    [],
  );

  const stop = useCallback((): Promise<Blob> => {
    return new Promise((resolve) => {
      const rec = recorder.current;
      if (!rec || rec.state === "inactive") return resolve(new Blob());
      done.current = resolve;
      rec.stop();
    });
  }, []);

  /** Throws a readable Error if the microphone can't be used. */
  const start = useCallback(async (options: RecordOptions = {}) => {
    const stream = options.stream ? new MediaStream(options.stream.getAudioTracks()) : await openMicrophone();
    ownStream.current = !options.stream;
    chunks.current = [];
    const rec = new MediaRecorder(stream);
    rec.ondataavailable = (e) => {
      if (e.data.size) chunks.current.push(e.data);
    };
    rec.onstop = () => {
      if (ownStream.current) stream.getTracks().forEach((t) => t.stop()); // turn the microphone off
      stopVad();
      if (timer.current) clearInterval(timer.current);
      setState("idle");
      done.current?.(new Blob(chunks.current, { type: rec.mimeType || "audio/webm" }));
      done.current = null;
    };
    recorder.current = rec;
    rec.start();
    setSeconds(0);
    setState("recording");
    timer.current = setInterval(() => setSeconds((s) => s + 1), 1000);
    if (options.onSilence) watchSilence(stream, options.onSilence, options.silenceMs);
  }, [stopVad, watchSilence]);

  return { supported, state, seconds, level, start, stop };
}

/** Throws a readable Error if the microphone (and the camera, if asked) can't be used. */
export async function openMicrophone(video = false): Promise<MediaStream> {
  try {
    return await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true },
      video: video ? { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: "user" } : false,
    });
  } catch (e) {
    const denied = e instanceof DOMException && e.name === "NotAllowedError";
    throw new Error(
      denied
        ? `${video ? "Camera or microphone" : "Microphone"} access was refused. Allow it in the browser's address bar, then try again.`
        : `No ${video ? "camera or microphone" : "microphone"} was found.`,
    );
  }
}

export function formatSeconds(total: number): string {
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}
