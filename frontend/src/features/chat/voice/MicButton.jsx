// 🎤 inside the message box, on the left. Pulses red while listening; a second tap stops.
export default function MicButton({ mic, disabled, onStart }) {
  return (
    <button
      type="button"
      onClick={() => (mic.listening ? mic.stop() : onStart())}
      disabled={disabled && !mic.listening}
      aria-label={mic.listening ? "Stop listening" : "Talk to Genie"}
      title={mic.listening ? "Stop listening" : "Talk to Genie"}
      className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-base disabled:opacity-50 ${
        mic.listening ? "animate-pulse bg-red-600 text-white" : "text-gray-500 hover:bg-orange-50"
      }`}
    >
      🎤
    </button>
  );
}
