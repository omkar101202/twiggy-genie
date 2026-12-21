// Shows an ApiError's message; the code is kept out of sight for the user.
export default function ErrorMessage({ error }) {
  if (!error) return null;
  return (
    <p className="rounded-lg bg-red-50 p-3 text-red-700" role="alert">
      {error.message}
    </p>
  );
}
