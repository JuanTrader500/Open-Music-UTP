/**
 * Máquina de estados del ciclo de vida del reproductor (patrón State, RF-001,
 * RF-002, RF-009, ESC-17).
 *
 * Reemplaza los booleanos dispersos (`isPlaying` / `player.ready`) por estados
 * explícitos que deciden cómo responder ante `play`, `toggle`, eventos del SDK
 * de YouTube y fallos de reproducción.
 */

export class PlayerState {
  name = "base";
  label = "Listo para reproducir";
  isPlaying = false;

  async handleToggle(_machine, _controller) {
    return undefined;
  }

  onSdkStateChange(machine, code) {
    switch (Number(code)) {
      case 1:
        return machine.transition(new PlayingState());
      case 2:
        return machine.transition(new PausedState());
      case 3:
        return machine.transition(new LoadingState("Cargando"));
      case 0:
        return machine.transition(new EndedState());
      case 5:
        return machine.transition(new PausedState("En cola"));
      case -1:
        return machine.transition(new LoadingState("Listo para reproducir"));
      default:
        return machine.state;
    }
  }

  onSdkError(machine, message) {
    return machine.transition(new FailedState(message));
  }
}

export class IdleState extends PlayerState {
  name = "idle";
  label = "Selecciona una canción para empezar.";
}

export class LoadingState extends PlayerState {
  name = "loading";

  constructor(label = "Cargando canción...") {
    super();
    this.label = label;
  }

  async handleToggle(machine, controller) {
    if (controller?.ready && machine.currentTrack) {
      await controller.resume();
    }
  }
}

export class PlayingState extends PlayerState {
  name = "playing";
  label = "Reproduciendo";
  isPlaying = true;

  async handleToggle(_machine, controller) {
    controller?.pause();
  }
}

export class PausedState extends PlayerState {
  name = "paused";

  constructor(label = "En pausa") {
    super();
    this.label = label;
  }

  async handleToggle(machine, controller) {
    if (!machine.currentTrack || !controller) return;
    if (controller.ready) {
      await controller.resume();
    } else {
      await controller.play(machine.currentTrack.track_id);
    }
  }
}

export class EndedState extends PlayerState {
  name = "ended";
  label = "Finalizado";

  async handleToggle(machine, controller) {
    if (!machine.currentTrack || !controller) return;
    await controller.play(machine.currentTrack.track_id);
  }
}

export class FailedState extends PlayerState {
  name = "failed";
  label = "Sin reproducción";

  constructor(errorMessage = "No fue posible reproducir esta canción.") {
    super();
    this.errorMessage = errorMessage;
  }

  async handleToggle(machine, controller) {
    if (!machine.currentTrack || !controller) return;
    machine.transition(new LoadingState("Cargando canción..."));
    await controller.play(machine.currentTrack.track_id);
  }
}

export class PlayerStateMachine {
  constructor({ onTransition } = {}) {
    this.state = new IdleState();
    this.currentTrack = null;
    this.errorMessage = "";
    this.onTransition = onTransition;
  }

  transition(nextState) {
    this.state = nextState;
    if (nextState instanceof FailedState) {
      this.errorMessage = nextState.errorMessage;
    } else if (nextState instanceof LoadingState || nextState instanceof PlayingState) {
      this.errorMessage = "";
    }
    this.onTransition?.(this.snapshot());
    return this.state;
  }

  requestPlay(track) {
    this.currentTrack = track;
    this.errorMessage = "";
    return this.transition(new LoadingState("Cargando canción..."));
  }

  async toggle(controller) {
    if (!this.currentTrack) return;
    await this.state.handleToggle(this, controller);
  }

  handleSdkState(code) {
    return this.state.onSdkStateChange(this, code);
  }

  handleSdkError(message) {
    return this.state.onSdkError(this, message);
  }

  reset() {
    this.currentTrack = null;
    this.errorMessage = "";
    return this.transition(new IdleState());
  }

  snapshot() {
    return {
      stateName: this.state.name,
      statusLabel: this.state.label,
      isPlaying: this.state.isPlaying,
      errorMessage: this.errorMessage,
    };
  }
}
