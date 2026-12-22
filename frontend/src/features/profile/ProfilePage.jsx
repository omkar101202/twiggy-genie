import { useEffect, useState } from "react";
import { getProfile, getProfileOptions, saveProfile } from "../../api/profile.js";
import Card from "../../components/ui/Card.jsx";
import ErrorMessage from "../../components/ui/ErrorMessage.jsx";
import Loading from "../../components/ui/Loading.jsx";
import Notice from "../../components/ui/Notice.jsx";
import ProfileForm from "./ProfileForm.jsx";
import TokensSection from "./tokens/TokensSection.jsx";

// Loads the options and the saved profile (if any), shows the form, and reports what saving did.
// Once a profile exists, a collapsed "Advanced" section for AI-assistant keys sits at the bottom.
export default function ProfilePage() {
  const [options, setOptions] = useState(null);
  const [profile, setProfile] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [saved, setSaved] = useState(null); // { notices } after a successful save
  const [version, setVersion] = useState(0); // remounts the form with the server's saved values

  useEffect(() => {
    Promise.all([
      getProfileOptions(),
      getProfile().catch((err) => (err.code === "PROFILE_NOT_SET" ? { profile: null } : Promise.reject(err))),
    ])
      .then(([opts, data]) => {
        setOptions(opts);
        setProfile(data.profile);
      })
      .catch(setLoadError);
  }, []);

  async function handleSave(body) {
    const data = await saveProfile(body);
    setProfile(data.profile);
    setSaved({ notices: data.notices });
    setVersion((v) => v + 1);
  }

  return (
    <>
      <Card className="max-w-xl">
        <h1 className="text-2xl font-bold text-orange-600">Your profile</h1>
        <p className="mt-1 text-sm text-gray-500">We use this to keep every dish safe for you and to deliver it.</p>
        <div className="mt-6 space-y-4">
          <ErrorMessage error={loadError} />
          {!options && !loadError && <Loading />}
          {saved && <Notice kind="success">Profile saved.</Notice>}
          {saved?.notices.map((n) => (
            <Notice key={n} kind="warning">
              {n}
            </Notice>
          ))}
          {options && <ProfileForm key={version} options={options} profile={profile} onSave={handleSave} />}
        </div>
      </Card>
      {profile && <TokensSection />}
    </>
  );
}
