// The sound for a new alert: two short, soft notes made by the browser itself.
const NOTES = [660, 880]; // in Hz, the second one higher
const NOTE_S = 0.15;
const FADE_S = 0.02; // in and out, so that nothing clicks
const LOUDNESS = 0.1; // of 1, the loudest

let context: AudioContext | undefined; // one for all the sounds

function playNotes(audio: AudioContext) {
  NOTES.forEach((pitch, at) => {
    const start = audio.currentTime + at * NOTE_S;
    const note = audio.createOscillator(); // a sine wave, unless told otherwise
    const volume = audio.createGain();
    note.frequency.value = pitch;
    volume.gain.setValueAtTime(0, start);
    volume.gain.linearRampToValueAtTime(LOUDNESS, start + FADE_S);
    volume.gain.linearRampToValueAtTime(0, start + NOTE_S);
    note.connect(volume).connect(audio.destination);
    note.start(start);
    note.stop(start + NOTE_S);
  });
}

// A browser allows sound only after a click or a key press on the page, and Safari only if the audio context is started
// during one. So every click and key press sees to it that the context is there and running.
function getReady() {
  if (window.AudioContext) {
    context ??= new AudioContext();
    // Refused after a key that doesn't count, such as Escape: the next click or key press asks again.
    context.resume().catch(() => {});
  }
}
// From the moment the app loads, so that the click on "Log in" counts, and before anything can stop the event.
document.addEventListener("click", getReady, true);
document.addEventListener("keydown", getReady, true);

export function playAlertSound() {
  // Not running: nobody has clicked yet, or the browser forbids sound. Notes given to it now would play late.
  if (context?.state === "running") {
    playNotes(context);
  }
}
