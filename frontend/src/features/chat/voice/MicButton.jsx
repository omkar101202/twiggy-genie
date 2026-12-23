// 🎤 Pulses red while listening; a second tap stops.
export default function MicButton({ mic, disabled, onStart }) {
  return (
    <button
      type="button"
      onClick={() => (mic.listening ? mic.stop() : onStart())}
      disabled={disabled && !mic.listening}
      aria-label={mic.listening ? "Stop listening" : "Talk to Genie"}
      title={mic.listening ? "Stop listening" : "Talk to Genie"}
      className={`mb-2 h-10 w-10 shrink-0 rounded-full text-lg disabled:opacity-50 ${
        mic.listening ? "animate-pulse bg-red-600 text-white" : "bg-orange-50 hover:bg-orange-100"
      }`}
    >
      🎤
    </button>
  );
}
