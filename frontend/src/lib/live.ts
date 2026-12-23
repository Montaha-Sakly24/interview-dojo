"use client";

// The live interview connection (protocol: backend/src/dojo/modules/interviews/live.py).
// The microphone is streamed while the candidate speaks and captions come back; then the
// agents' replies arrive one by one instead of all at the end.
//
// It is an enhancement: every method fails with a status-0 ApiError when the connection
// is lost, and the room then goes through the ordinary REST routes.

import { API_URL, ApiError, api, tokens } from "./api";
import type { Interview, Transcription } from "./types";

const OPEN_TIMEOUT_MS = 5000;

type ServerMessage =
  | { type: "ready" }
  | { type: "caption"; text: string }
  | ({ type: "transcript" } & Transcription)
  | { type: "progress"; stage: "evaluate" | "coach"; feedback?: string }
  | { type: "interview"; interview: Interview }
  | { type: "error"; status: number; code: string; message: string };

type Waiting = { type: ServerMessage["type"]; resolve: (m: ServerMessage) => void; reject: (e: Error) => void };

const lost = () => new ApiError(0, "connection_lost", "The live connection was lost.");

export class LiveConnection {
  private waiting: Waiting | null = null;
  private streaming = false;
  private context: AudioContext | null = null;
  private onCaption: ((text: string) => void) | null = null;
  private onFeedback: ((text: string) => void) | null = null;

  private constructor(private socket: WebSocket) {
    socket.onmessage = (event) => this.receive(JSON.parse(event.data));
    socket.onclose = () => {
      this.streaming = false;
      this.waiting?.reject(lost());
      this.waiting = null;
      this.context?.close();
      this.context = null;
    };
  }

  static async open(interviewId: string, microphone: MediaStream): Promise<LiveConnection> {
    await api(`/interviews/${interviewId}`); // refreshes an expired token: a WebSocket can't
    const socket = new WebSocket(`${API_URL.replace(/^http/, "ws")}/interviews/${interviewId}/live`);
    socket.binaryType = "arraybuffer";
    const connection = new LiveConnection(socket);
    const timeout = setTimeout(() => socket.close(), OPEN_TIMEOUT_MS);
    try {
      const ready = connection.expect("ready");
      socket.onopen = () => connection.send({ type: "auth", token: tokens.access });
      await ready;
      await connection.attach(microphone);
      return connection;
    } catch (e) {
      connection.close();
      throw e;
    } finally {
      clearTimeout(timeout);
    }
  }

  get isOpen() {
    return this.socket.readyState === WebSocket.OPEN;
  }

  /** Stream the microphone until finishAnswer(). */
  startAnswer(onCaption: (text: string) => void) {
    this.onCaption = onCaption;
    this.send({ type: "start" });
    this.streaming = true;
  }

  /** The accurate transcript of the whole answer. */
  async finishAnswer(): Promise<Transcription> {
    this.streaming = false;
    this.onCaption = null;
    const transcript = this.expect("transcript");
    this.send({ type: "stop" });
    return (await transcript) as Transcription & ServerMessage;
  }

  /** Submit the answer. onFeedback is called as soon as the Coach is done, while the
   * Interviewer is still preparing the next question. */
  async answer(position: number, answer: string, onFeedback: (text: string) => void): Promise<Interview> {
    this.onFeedback = onFeedback;
    const reply = this.expect("interview");
    this.send({ type: "answer", position, answer });
    return ((await reply) as Extract<ServerMessage, { type: "interview" }>).interview;
  }

  close() {
    this.socket.close();
  }

  private async attach(microphone: MediaStream) {
    const context = new AudioContext();
    this.context = context;
    await context.audioWorklet.addModule("/pcm-worklet.js");
    const pcm = new AudioWorkletNode(context, "pcm");
    pcm.port.onmessage = (event) => {
      if (this.streaming && this.isOpen) this.socket.send(event.data);
    };
    context.createMediaStreamSource(new MediaStream(microphone.getAudioTracks())).connect(pcm);
    pcm.connect(context.destination); // silent, but an unconnected node may not run
  }

  private send(message: object) {
    if (this.isOpen) this.socket.send(JSON.stringify(message));
  }

  private expect(type: ServerMessage["type"]): Promise<ServerMessage> {
    if (this.socket.readyState > WebSocket.OPEN) return Promise.reject(lost());
    return new Promise((resolve, reject) => {
      this.waiting = { type, resolve, reject };
    });
  }

  private receive(message: ServerMessage) {
    if (message.type === "caption") this.onCaption?.(message.text);
    else if (message.type === "progress") {
      if (message.feedback) this.onFeedback?.(message.feedback);
    } else if (message.type === "error") {
      this.waiting?.reject(new ApiError(message.status, message.code, message.message));
      this.waiting = null;
    } else if (this.waiting?.type === message.type) {
      this.waiting.resolve(message);
      this.waiting = null;
    }
  }
}
