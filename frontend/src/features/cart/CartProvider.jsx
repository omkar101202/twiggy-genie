import { useCallback, useEffect, useMemo, useState } from "react";
import * as cartApi from "../../api/cart.js";
import { useAuth } from "../auth/useAuth.js";
import { CartContext } from "./cartContext.js";
import ReplaceCartDialog from "./ReplaceCartDialog.jsx";

// Holds the logged-in user's cart so the header count, menu buttons and cart page agree.
// Every rule is checked by the backend; this only shows its answers.
export default function CartProvider({ children }) {
  const { user } = useAuth();
  const [cart, setCart] = useState(null);
  const [loading, setLoading] = useState(false);
  const [conflict, setConflict] = useState(null); // { change, message } when another restaurant is in the cart

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      setCart(await cartApi.getCart());
    } catch {
      setCart(null); // e.g. no profile yet: the pages show that themselves
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (user) refresh();
    else setCart(null);
  }, [user, refresh]);

  // Returns the new cart, or throws the ApiError. A restaurant conflict opens the replace dialog instead.
  const change = useCallback(async (body) => {
    try {
      const next = await cartApi.changeCart(body);
      setCart(next);
      return next;
    } catch (err) {
      if (err.code === "RESTAURANT_CONFLICT") {
        setConflict({ change: body, message: err.message });
        return null;
      }
      refresh(); // a refused dish may still have saved extra allergens
      throw err;
    }
  }, [refresh]);

  const empty = useCallback(async () => setCart(await cartApi.emptyCart()), []);

  const quantityOf = useCallback(
    (dishId) => cart?.items.find((i) => i.dish_id === dishId)?.quantity ?? 0,
    [cart],
  );

  const value = useMemo(
    () => ({ cart, loading, quantityOf, change, empty, refresh }),
    [cart, loading, quantityOf, change, empty, refresh],
  );

  return (
    <CartContext.Provider value={value}>
      {children}
      {conflict && (
        <ReplaceCartDialog
          message={conflict.message}
          error={conflict.error}
          onCancel={() => setConflict(null)}
          onReplace={async () => {
            try {
              await change({ ...conflict.change, replace_cart: true });
              setConflict(null);
            } catch (err) {
              // The new dish was refused, so the old cart is unchanged. Say why.
              setConflict((c) => ({ ...c, error: err.message }));
            }
          }}
        />
      )}
    </CartContext.Provider>
  );
}
