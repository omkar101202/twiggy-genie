import { useEffect, useState } from "react";
import { getPastOrderDishes } from "../../api/suggestions.js";

// The "Order again" suggestions. They are only a shortcut, so a failure just shows none.
export function usePastOrders() {
  const [dishes, setDishes] = useState([]);
  useEffect(() => {
    let active = true;
    getPastOrderDishes()
      .then((r) => active && setDishes(r.dishes ?? []))
      .catch(() => active && setDishes([]));
    return () => {
      active = false;
    };
  }, []);
  return dishes;
}
