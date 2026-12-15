let completionAudioContext: AudioContext | null = null;

function getCompletionAudioContext(): AudioContext | null {
  if (typeof window === "undefined") return null;

  const current = completionAudioContext;
  if (current && current.state !== "closed") {
    return current;
  }

  try {
    completionAudioContext = new AudioContext();
    return completionAudioContext;
  } catch {
    return null;
  }
}

async function ensureAudioContextReady(context: AudioContext | null): Promise<AudioContext | null> {
  if (!context) return null;
  if (context.state === "suspended") {
    try {
      await context.resume();
    } catch {
      return null;
    }
  }
  return context;
}

export async function playCompletionChime(): Promise<void> {
  const context = await ensureAudioContextReady(getCompletionAudioContext());
  if (!context) return;

  const start = context.currentTime + 0.02;
  const masterGain = context.createGain();
  masterGain.gain.value = 0.18;
  masterGain.connect(context.destination);

  const notes = [523.25, 659.25, 783.99];

  notes.forEach((frequency, index) => {
    const oscillator = context.createOscillator();
    const noteGain = context.createGain();
    const offset = index * 0.12;

    oscillator.type = "sine";
    oscillator.frequency.value = frequency;

    noteGain.gain.setValueAtTime(0.0001, start + offset);
    noteGain.gain.exponentialRampToValueAtTime(0.35, start + offset + 0.02);
    noteGain.gain.exponentialRampToValueAtTime(0.0001, start + offset + 0.28);

    oscillator.connect(noteGain);
    noteGain.connect(masterGain);
    oscillator.start(start + offset);
    oscillator.stop(start + offset + 0.3);
  });

  window.setTimeout(() => {
    try {
      masterGain.disconnect();
    } catch {
      // Ignore disposal failures.
    }
  }, 700);
}

export async function armCompletionAudio(): Promise<void> {
  await ensureAudioContextReady(getCompletionAudioContext());
}
