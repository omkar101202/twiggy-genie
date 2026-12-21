import { useEffect, useState } from "react";

// Runs an API call when the component mounts and tracks loading, data and error.
export function useApi(call) {
  const [state, setState] = useState({ loading: true, data: null, error: null });

  useEffect(() => {
    let active = true;
    call()
      .then((data) => active && setState({ loading: false, data, error: null }))
      .catch((error) => active && setState({ loading: false, data: null, error }));
    return () => {
      active = false;
    };
  }, [call]);

  return state;
}
