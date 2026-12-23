import IconButton from "../IconButton.jsx";

// A small speaker icon in the Genie header: reads replies aloud when on. Off by default. Replies to a
// message sent by voice are read aloud even when it is off; typed messages follow the switch.
export default function SpeakerToggle({ speaker }) {
  if (!speaker.supported) return null;
  return (
    <IconButton
      label={speaker.on ? "Reading replies aloud: tap to stop" : "Read replies aloud"}
      pressed={speaker.on}
      onClick={speaker.toggle}
    >
      {speaker.on ? "🔊" : "🔈"}
    </IconButton>
  );
}
