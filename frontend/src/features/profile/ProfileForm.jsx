import { useState } from "react";
import Button from "../../components/ui/Button.jsx";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Select from "../../components/ui/Select.jsx";
import TextField from "../../components/ui/TextField.jsx";
import AllergenPicker from "./AllergenPicker.jsx";
import DietPicker from "./DietPicker.jsx";
import LocationField from "./LocationField.jsx";

function initialState(profile) {
  return {
    diet: profile?.diet ?? "",
    allergens: profile?.allergens ?? [],
    city: profile?.city ?? "",
    address: profile?.address ?? "",
    budget: profile?.budget != null ? String(profile.budget) : "",
    coords: profile?.location === "my_location" ? { lat: profile.lat, lng: profile.lng } : null,
  };
}

// The profile fields. Saving always sends diet, allergens, city and address together.
export default function ProfileForm({ options, profile, onSave }) {
  const [form, setForm] = useState(() => initialState(profile));
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (key) => (value) => setForm((f) => ({ ...f, [key]: value }));

  // A new city means a new centre: the old location no longer applies.
  const changeCity = (city) => setForm((f) => ({ ...f, city, coords: null }));

  async function handleSubmit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const body = { diet: form.diet, allergens: form.allergens, city: form.city, address: form.address };
    if (form.budget.trim() !== "") body.budget = Number(form.budget);
    if (form.coords) Object.assign(body, form.coords);
    try {
      await onSave(body);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const cities = options.cities.map((c) => ({ value: c, label: c }));
  return (
    <form onSubmit={handleSubmit} className="space-y-6 text-left">
      <DietPicker diets={options.diets} value={form.diet} onChange={set("diet")} />
      <AllergenPicker
        common={options.allergens}
        value={form.allergens}
        onChange={set("allergens")}
        unrecognised={profile?.unrecognised_allergens ?? []}
        maxLength={options.limits.max_allergen_length}
      />
      <Select label="City" value={form.city} onChange={changeCity} options={cities} placeholder="Choose a city" />
      <TextField
        label="Address"
        value={form.address}
        onChange={set("address")}
        maxLength={options.limits.max_address_length}
        placeholder="Flat, street, area"
      />
      <LocationField key={form.city} city={form.city} coords={form.coords} onChange={set("coords")} />
      <TextField
        label="Usual budget in rupees (optional)"
        type="number"
        min="1"
        step="1"
        value={form.budget}
        onChange={set("budget")}
        placeholder="No budget"
      />
      <ErrorMessage error={error} />
      <Button type="submit" disabled={busy} className="w-full">
        {busy ? "Saving…" : "Save profile"}
      </Button>
    </form>
  );
}
