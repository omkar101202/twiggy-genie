import ToggleButton from "../../components/ui/ToggleButton.jsx";

// One button per diet; exactly one can be chosen.
export default function DietPicker({ diets, value, onChange }) {
  return (
    <fieldset>
      <legend className="block text-sm font-medium text-gray-700">Diet</legend>
      <div className="mt-2 flex flex-wrap gap-2">
        {diets.map((d) => (
          <ToggleButton key={d.value} on={value === d.value} onClick={() => onChange(d.value)}>
            {d.label}
          </ToggleButton>
        ))}
      </div>
    </fieldset>
  );
}
