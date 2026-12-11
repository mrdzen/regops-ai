// A fake EventSource for Vitest (jsdom has none): the test pushes events and errors by hand.
import type { EventSourceLike } from "../api/events";
import type { Investigation, RunEvent } from "../api/types";

export class FakeEventSource implements EventSourceLike {
  static all: FakeEventSource[] = [];
  readyState = 0;
  onopen: ((ev: Event) => unknown) | null = null;
  onerror: ((ev: Event) => unknown) | null = null;
  closed = false;
  private listeners = new Map<string, ((ev: MessageEvent<string>) => void)[]>();

  constructor(readonly url: string) {
    FakeEventSource.all.push(this);
  }

  static reset() {
    FakeEventSource.all = [];
  }

  static last(): FakeEventSource {
    const s = FakeEventSource.all.at(-1);
    if (!s) throw new Error("no EventSource was opened");
    return s;
  }

  addEventListener(type: string, listener: (ev: MessageEvent<string>) => void) {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }

  close() {
    this.closed = true;
    this.readyState = 2;
  }

  open() {
    this.readyState = 1;
    this.onopen?.(new Event("open"));
  }

  private emit(type: string, data: unknown, id?: string) {
    const ev = new MessageEvent<string>(type, { data: JSON.stringify(data), lastEventId: id ?? "" });
    for (const l of this.listeners.get(type) ?? []) l(ev);
  }

  step(e: RunEvent) {
    this.emit("step", e, String(e.seq));
  }

  steps(es: RunEvent[]) {
    for (const e of es) this.step(e);
  }

  end(run: Investigation) {
    this.emit("end", run);
  }

  /** A dropped connection the browser retries (readyState CONNECTING), or one closed for good (CLOSED). */
  fail(forGood: boolean) {
    this.readyState = forGood ? 2 : 0;
    this.onerror?.(new Event("error"));
  }
}

export const fakeEventSource = (url: string) => new FakeEventSource(url);
