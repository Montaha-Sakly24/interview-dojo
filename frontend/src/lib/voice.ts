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

  useEffect(() => {
    return () => {
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    };
  }, []);

  const speak = useCallback(
    (text: string) => {
      if (!("speechSynthesis" in window)) return;
      const synth = window.speechSynthesis;
      synth.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = SPEECH_LANG[language];
      // Prefer a voice of the right language: the default one may read French with an English accent.
      const voice = synth.getVoices().find((v) => v.lang.toLowerCase().startsWith(language));
      if (voice) utterance.voice = voice;
      utterance.rate = 0.95;
      utterance.onstart = () => setSpeaking(true);
      utterance.onend = utterance.onerror = () => setSpeaking(false);
      synth.speak(utterance);
    },
    [language],
  );

  const stop = useCallback(() => {
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    setSpeaking(false);
  }, []);

  return { supported, speaking, speak, stop };
}

export type RecorderState = "idle" | "recording";

/** Records the microphone. stop() resolves with the recording. */
export function useRecorder() {
  const supported = useBrowserValue(() => !!navigator.mediaDevices?.getUserMedia && "MediaRecorder" in window);
  const [state, setState] = useState<RecorderState>("idle");
  const [seconds, setSeconds] = useState(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const done = useRef<((blob: Blob) => void) | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    return () => {
      if (timer.current) clearInterval(timer.current);
      recorder.current?.stream.getTracks().forEach((t) => t.stop());
    };
  }, []);

  const stop = useCallback((): Promise<Blob> => {
    return new Promise((resolve) => {
      const rec = recorder.current;
      if (!rec || rec.state === "inactive") return resolve(new Blob());
      done.current = resolve;
      rec.stop();
    });
  }, []);

  /** Throws a readable Error if the microphone can't be used. */
  const start = useCallback(async () => {
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch (e) {
      const denied = e instanceof DOMException && e.name === "NotAllowedError";
      throw new Error(
        denied
          ? "Microphone access was refused. Allow it in the browser's address bar, then try again."
          : "No microphone was found.",
      );
    }
    chunks.current = [];
    const rec = new MediaRecorder(stream);
    rec.ondataavailable = (e) => {
      if (e.data.size) chunks.current.push(e.data);
    };
    rec.onstop = () => {
      stream.getTracks().forEach((t) => t.stop()); // turn the microphone off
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
  }, []);

  return { supported, state, seconds, start, stop };
}

export function formatSeconds(total: number): string {
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}
