import { describe, expect, it, vi } from "vitest";

import { createUnplayableHandler } from "./errorHandler";
import { PlayerEventBus } from "./events";
import { ListeningTracker } from "./listeningTracker";
import { loadSavedVolume, YouTubePlayer } from "./playerController";
import {
  EndedState,
  FailedState,
  IdleState,
  LoadingState,
  PausedState,
  PlayerStateMachine,
  PlayingState,
} from "./playerState";
import {
  buildShuffleOrder,
  PlaybackQueue,
  shouldRestartOnPrevious,
} from "./queue";

const trackA = {
  track_id: "t1",
  title: "Uno",
  artist: { id: 1, name: "A" },
  genre: { id: 1, code: "rock", name: "Rock" },
  duration_s: 200,
};
const trackB = { ...trackA, track_id: "t2", title: "Dos" };
const trackC = { ...trackA, track_id: "t3", title: "Tres" };

describe("Patrón State · PlayerStateMachine (ESC-17)", () => {
  it("transiciona Idle -> Loading -> Playing -> Paused -> Ended -> Failed", async () => {
    const snapshots = [];
    const machine = new PlayerStateMachine({
      onTransition: (s) => snapshots.push(s.stateName),
    });

    expect(machine.state).toBeInstanceOf(IdleState);
    machine.requestPlay(trackA);
    expect(machine.state).toBeInstanceOf(LoadingState);

    machine.handleSdkState(1);
    expect(machine.state).toBeInstanceOf(PlayingState);

    const controller = { ready: true, pause: vi.fn(), resume: vi.fn(), play: vi.fn() };
    await machine.toggle(controller);
    expect(controller.pause).toHaveBeenCalledTimes(1);

    machine.handleSdkState(2);
    expect(machine.state).toBeInstanceOf(PausedState);
    await machine.toggle(controller);
    expect(controller.resume).toHaveBeenCalledTimes(1);

    machine.handleSdkState(0);
    expect(machine.state).toBeInstanceOf(EndedState);

    machine.handleSdkError("Bloqueado");
    expect(machine.state).toBeInstanceOf(FailedState);
    expect(machine.errorMessage).toBe("Bloqueado");
    expect(snapshots).toEqual(["loading", "playing", "paused", "ended", "failed"]);
  });
});

describe("Patrón Observer · PlayerEventBus + ListeningTracker + UnplayableHandler", () => {
  it("ListeningTracker acumula solo tiempo en reproducción e ignora pausas (ESC-16)", async () => {
    let clock = 1_000;
    const api = { recordListeningEvent: vi.fn().mockResolvedValue({ id: 1 }) };
    const tracker = new ListeningTracker({
      api,
      isAuthenticated: () => true,
      now: () => clock,
    });

    tracker.startTrack(trackA);
    tracker.setPlaying(true);
    clock += 20_000; // +20s reproduciendo
    tracker.setPlaying(false);
    clock += 60_000; // 60s en pausa no suman
    tracker.setPlaying(true);
    clock += 25_000; // +25s reproduciendo

    const result = await tracker.flush();
    expect(result).toEqual({ id: 1 });
    expect(api.recordListeningEvent).toHaveBeenCalledWith(
      expect.objectContaining({
        track_id: "t1",
        seconds_listened: 45,
        duration_s: 200,
      }),
    );
  });

  it("no envía evento si el usuario es invitado", async () => {
    let clock = 0;
    const api = { recordListeningEvent: vi.fn() };
    const tracker = new ListeningTracker({
      api,
      isAuthenticated: () => false,
      now: () => clock,
    });

    tracker.startTrack(trackA);
    tracker.setPlaying(true);
    clock += 40_000;
    expect(await tracker.flush()).toBeNull();
    expect(api.recordListeningEvent).not.toHaveBeenCalled();
  });

  it("ListeningTracker.sync guarda checkpoint inicial y luego actualiza sin duplicar eventos", async () => {
    let clock = 1_000;
    const api = {
      recordListeningEvent: vi.fn().mockResolvedValue({ id: 77, seconds_listened: 15 }),
      updateListeningEvent: vi.fn().mockResolvedValue({ id: 77, seconds_listened: 42 }),
    };
    const tracker = new ListeningTracker({
      api,
      isAuthenticated: () => true,
      now: () => clock,
    });

    tracker.startTrack(trackA);
    tracker.setPlaying(true);
    clock += 15_000;

    const first = await tracker.sync();
    expect(first).toEqual({ id: 77, seconds_listened: 15 });
    expect(api.recordListeningEvent).toHaveBeenCalledTimes(1);

    clock += 27_000;
    const updated = await tracker.flush();
    expect(updated).toEqual({ id: 77, seconds_listened: 42 });
    expect(api.recordListeningEvent).toHaveBeenCalledTimes(1);
    expect(api.updateListeningEvent).toHaveBeenCalledWith(77, {
      seconds_listened: 42,
      duration_s: 200,
    });
  });

  it("Observer notifica fin de pista y pista no reproducible (ESC-17)", async () => {
    const bus = new PlayerEventBus();
    const api = { markUnplayable: vi.fn().mockResolvedValue(null) };
    const onAdvance = vi.fn();
    const onMarked = vi.fn();
    const onNotice = vi.fn();

    const handler = createUnplayableHandler({
      api,
      onTrackMarked: onMarked,
      onNotice,
      onAdvance,
    });
    bus.subscribe("track:unplayable", handler);

    bus.emit("track:unplayable", {
      track: trackA,
      errorCode: 150,
      message: "No embebible",
    });

    await new Promise((r) => setTimeout(r, 0));
    expect(onNotice).toHaveBeenCalledWith("No embebible");
    expect(api.markUnplayable).toHaveBeenCalledWith("t1");
    expect(onMarked).toHaveBeenCalledWith("t1");
    expect(onAdvance).toHaveBeenCalledWith(trackA);
  });
});

describe("Cola y volumen sin patrón de comportamiento (ESC-18)", () => {
  it("aplica regla de anterior > 5s vs <= 5s (RN-001)", () => {
    expect(shouldRestartOnPrevious(6, 5)).toBe(true);
    expect(shouldRestartOnPrevious(5, 5)).toBe(false);

    const queue = new PlaybackQueue({ previousThresholdS: 5 });
    queue.setList([trackA, trackB, trackC], "t2");

    expect(queue.previous(8)).toEqual({ action: "restart", track: trackB });
    expect(queue.previous(3)).toEqual({ action: "play", track: trackA });
  });

  it("combina aleatorio sin repetición (RN-011) y modos repetir (RF-007)", () => {
    const queue = new PlaybackQueue({ rng: () => 0.25 });
    queue.setList([trackA, trackB, trackC], "t1");
    queue.setShuffle(true);
    queue.setRepeatMode("all");

    const visited = [queue.currentTrack.track_id];
    visited.push(queue.next({ manual: false }).track.track_id);
    visited.push(queue.next({ manual: false }).track.track_id);
    expect(new Set(visited)).toEqual(new Set(["t1", "t2", "t3"]));

    queue.setRepeatMode("one");
    expect(queue.next({ manual: false })).toEqual({
      action: "replay",
      track: queue.currentTrack,
    });
  });

  it("permite agregar como siguiente y al final (RF-008)", () => {
    const order = buildShuffleOrder(4, 2, () => 0.5);
    expect(order[0]).toBe(2);
    expect(new Set(order)).toEqual(new Set([0, 1, 2, 3]));

    const queue = new PlaybackQueue();
    queue.setList([trackA], "t1");
    queue.enqueue(trackC);
    queue.addNext(trackB);
    expect(queue.orderedTracks.map((t) => t.track_id)).toEqual(["t1", "t2", "t3"]);
  });

  it("persiste y lee el volumen en localStorage (RF-006)", () => {
    const store = new Map();
    const storage = {
      getItem: (k) => store.get(k) ?? null,
      setItem: (k, v) => store.set(k, v),
    };
    const yt = new YouTubePlayer({ storage });
    yt.setVolume(42);
    expect(loadSavedVolume(storage)).toBe(42);
  });
});
