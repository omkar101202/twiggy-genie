// "🔊 Read replies" in the Genie header. Off by default. Replies to a message sent by voice are read
// aloud even when it is off; typed messages follow the switch.
export default function SpeakerToggle({ speaker }) {
  if (!speaker.supported) return null;
  return (
    <label className="flex cursor-pointer items-center gap-1.5 text-xs text-gray-500" title="Read Genie's replies aloud">
      <input type="checkbox" checked={speaker.on} onChange={speaker.toggle} className="accent-orange-600" />
      🔊 Read replies
    </label>
  );
}
