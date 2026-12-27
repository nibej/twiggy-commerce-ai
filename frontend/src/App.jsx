import { useEffect, useState } from "react";
import {
  authAPI,
  restaurantAPI,
  cartAPI,
  orderAPI,
  genieAPI,
} from "./services/api";

function App() {
  const [token, setToken] = useState(
    localStorage.getItem("twiggy_token")
  );

  const [profile, setProfile] = useState(null);
  const [restaurants, setRestaurants] = useState([]);
  const [selectedRestaurant, setSelectedRestaurant] = useState(null);
  const [menu, setMenu] = useState([]);
  const [cart, setCart] = useState({
    items: [],
    item_count: 0,
    subtotal: 0,
  });

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState("Bangalore");
  const [search, setSearch] = useState("");

  const [menuFilters, setMenuFilters] = useState({
    search: "",
    max_price: "",
    max_spice_level: "",
    jain_friendly: false,
  });

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [showCart, setShowCart] = useState(false);
  const [preview, setPreview] = useState(null);
  const [orders, setOrders] = useState([]);
  const [placedOrder, setPlacedOrder] = useState(null);
  const [showOrders, setShowOrders] = useState(false);
  const [checkoutLoading, setCheckoutLoading] = useState(false);
  const [confirmingOrder, setConfirmingOrder] = useState(false);

  // Keep the same conversation ID so Genie can retain context between messages.
  const [conversationId, setConversationId] = useState(() => {
    let savedId = localStorage.getItem("twiggy_genie_conversation_id");
    if (!savedId) {
      savedId = window.crypto?.randomUUID
        ? window.crypto.randomUUID()
        : `genie-${Date.now()}-${Math.random().toString(36).slice(2)}`;
      localStorage.setItem("twiggy_genie_conversation_id", savedId);
    }
    return savedId;
  });
  const [showGenie, setShowGenie] = useState(false);
  const [genieInput, setGenieInput] = useState("");
  const [genieLoading, setGenieLoading] = useState(false);
  const [genieMessages, setGenieMessages] = useState([
    {
      role: "assistant",
      content: "Hi! I'm Genie. I can help you find restaurants, explore menus, and manage your Twiggy order. What are you craving?",
    },
  ]);

  useEffect(() => {
    if (token) loadProfile();
  }, [token]);

  async function loadProfile() {
    try {
      const response = await authAPI.getProfile();
      setProfile(response.data);
      setCity(response.data.city);
    } catch {
      logout();
    }
  }

  async function handleLogin(event) {
    event.preventDefault();
    setLoading(true);
    setError("");

    try {
      const response = await authAPI.login({ email, password });
      const accessToken = response.data.access_token;

      localStorage.setItem("twiggy_token", accessToken);
      setToken(accessToken);
    } catch (err) {
      setError(
        err.response?.data?.detail || "Unable to log in."
      );
    } finally {
      setLoading(false);
    }
  }

  function logout() {
    localStorage.removeItem("twiggy_token");
    setToken(null);
    setProfile(null);
    setRestaurants([]);
    setMenu([]);
    setSelectedRestaurant(null);
    setCart({ items: [], item_count: 0, subtotal: 0 });
    localStorage.removeItem("twiggy_genie_conversation_id");
    const newConversationId = window.crypto?.randomUUID
      ? window.crypto.randomUUID()
      : `genie-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    localStorage.setItem("twiggy_genie_conversation_id", newConversationId);
    setConversationId(newConversationId);
    setGenieMessages([
      {
        role: "assistant",
        content: "Hi! I'm Genie. I can help you find restaurants, explore menus, and manage your Twiggy order. What are you craving?",
      },
    ]);
    setShowGenie(false);
  }

  async function searchRestaurants(event) {
    event?.preventDefault();
    setLoading(true);
    setError("");
    setNotice("");
    setSelectedRestaurant(null);

    try {
      const response = await restaurantAPI.search({
        city,
        search: search || undefined,
        sort_by: "rating",
        page: 1,
        page_size: 20,
      });

      setRestaurants(response.data.restaurants);
    } catch (err) {
      const detail = err.response?.data?.detail;

      setError(
        Array.isArray(detail)
          ? detail.map((item) => item.msg).join(", ")
          : typeof detail === "string"
            ? detail
            : "Unable to load restaurants."
      );
    } finally {
      setLoading(false);
    }
  }

  async function openRestaurant(restaurant) {
    setSelectedRestaurant(restaurant);
    setMenu([]);
    setError("");
    setNotice("");
    setMenuFilters({
      search: "",
      max_price: "",
      max_spice_level: "",
      jain_friendly: false,
    });

    await loadMenu(restaurant.id, {});
  }

  async function loadMenu(restaurantId, filters = {}) {
    setLoading(true);
    setError("");

    try {
      const params = {};

      if (
        filters.search &&
        filters.search.trim()
      ) {
        params.search = filters.search.trim();
      }

      if (
        filters.max_price !== undefined &&
        filters.max_price !== null &&
        filters.max_price !== ""
      ) {
        params.max_price = Number(filters.max_price);
      }

      if (
        filters.max_spice_level !== undefined &&
        filters.max_spice_level !== null &&
        filters.max_spice_level !== ""
      ) {
        params.max_spice_level = Number(filters.max_spice_level);
      }

      if (filters.jain_friendly === true) {
        params.jain_friendly = true;
      }

      const response = await restaurantAPI.getMenu(
        restaurantId,
        params
      );

      setMenu(response.data.dishes);
    } catch (err) {
      const detail = err.response?.data?.detail;

      setError(
        Array.isArray(detail)
          ? detail.map((item) => item.msg).join(", ")
          : typeof detail === "string"
            ? detail
            : "Unable to load menu."
      );
    } finally {
      setLoading(false);
    }
  }

  async function applyMenuFilters(event) {
    event.preventDefault();

    if (!selectedRestaurant) return;

    await loadMenu(selectedRestaurant.id, menuFilters);
  }

  async function loadCart() {
    try {
      const response = await cartAPI.get();
      setCart(response.data);
    } catch (err) {
      setError(
        err.response?.data?.detail || "Unable to load cart."
      );
    }
  }

  async function addToCart(dish) {
    setLoading(true);
    setError("");
    setNotice("");

    try {
      const response = await cartAPI.add(dish.id, 1);
      setCart(response.data);
      setNotice(`${dish.name} added to your cart.`);
    } catch (err) {
      setError(
        typeof err.response?.data?.detail === "string"
          ? err.response.data.detail
          : err.response?.data?.detail?.message ||
              "Unable to add this dish."
      );
    } finally {
      setLoading(false);
    }
  }

  async function updateQuantity(itemId, quantity) {
    if (quantity < 1 || quantity > 99) return;

    try {
      const response = await cartAPI.update(itemId, quantity);
      setCart(response.data);
      setError("");
    } catch (err) {
      setError(
        err.response?.data?.detail || "Unable to update quantity."
      );
    }
  }

  async function removeCartItem(itemId) {
    try {
      const response = await cartAPI.remove(itemId);
      setCart(response.data);
      setError("");
      setNotice("Item removed from cart.");
    } catch (err) {
      setError(
        err.response?.data?.detail || "Unable to remove item."
      );
    }
  }

  async function toggleCart() {
    const nextState = !showCart;
    setShowCart(nextState);

    if (nextState) {
      await loadCart();
    }
  }

  useEffect(() => {
    if (profile) {
      searchRestaurants();
      loadCart();
    }
  }, [profile]);

  async function sendGenieMessage(messageText = genieInput) {
    const message = messageText.trim();
    if (!message || genieLoading) return;

    setGenieInput("");
    setGenieLoading(true);
    setError("");
    setGenieMessages((current) => [...current, { role: "user", content: message }]);

    try {
      const response = await genieAPI.chat(message, conversationId);
      const answer = response.data?.response ?? response.data?.message ?? response.data;
      const answerText = Array.isArray(answer)
        ? answer
            .filter((block) => block && block.type === "text")
            .map((block) => block.text || "")
            .join("\n")
        : typeof answer === "string"
          ? answer
          : JSON.stringify(answer);

      setGenieMessages((current) => [
        ...current,
        {
          role: "assistant",
          content: answerText || "I couldn't generate a response. Please try again.",
        },
      ]);

      // Genie may have added or removed cart items through its MCP tools.
      await loadCart();
    } catch (err) {
      const detail = err.response?.data?.detail;
      const messageText = Array.isArray(detail)
        ? detail.map((item) => item.msg || item.message || "").filter(Boolean).join(", ")
        : typeof detail === "string"
          ? detail
          : "Genie is temporarily unavailable. Please try again.";
      setGenieMessages((current) => [
        ...current,
        { role: "assistant", content: messageText },
      ]);
    } finally {
      setGenieLoading(false);
    }
  }

  function startNewGenieConversation() {
    const newId = window.crypto?.randomUUID
      ? window.crypto.randomUUID()
      : `genie-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    localStorage.setItem("twiggy_genie_conversation_id", newId);
    setConversationId(newId);
    setGenieMessages([
      {
        role: "assistant",
        content: "New conversation started. What would you like to order?",
      },
    ]);
  }

  async function startCheckout() {
  setCheckoutLoading(true);
  setError("");
  setNotice("");
  setPreview(null);
  setPlacedOrder(null);

  try {
    const response = await orderAPI.preview();
    setPreview(response.data);
    setShowCart(false);
  } catch (err) {
    const detail = err.response?.data?.detail;
    setError(
      typeof detail === "string"
        ? detail
        : "Unable to generate order preview."
    );
  } finally {
    setCheckoutLoading(false);
  }
}

async function confirmAndPlaceOrder() {
  if (!preview?.confirmation_id || confirmingOrder) return;

  setConfirmingOrder(true);
  setError("");
  setNotice("");

  try {
    const response = await orderAPI.place(
      preview.confirmation_id
    );

    setPlacedOrder(response.data);
    setPreview(null);

    await loadCart();
    await loadOrders();

    setNotice("Your order has been placed successfully!");
  } catch (err) {
    const detail = err.response?.data?.detail;

    setError(
      typeof detail === "string"
        ? detail
        : "Unable to place your order. Please preview your cart again."
    );

    // A failed confirmation should not be reused.
    setPreview(null);
  } finally {
    setConfirmingOrder(false);
  }
}

async function loadOrders() {
  try {
    const response = await orderAPI.list();
    setOrders(Array.isArray(response.data) ? response.data : response.data.orders || []);
  } catch (err) {
    const detail = err.response?.data?.detail;
    setError(
      typeof detail === "string"
        ? detail
        : "Unable to load your orders."
    );
  }
}

async function openOrderHistory() {
  setShowOrders(true);
  setPreview(null);
  setPlacedOrder(null);
  await loadOrders();
}

async function trackOrder(orderId) {
  setError("");

  try {
    const response = await orderAPI.track(orderId);

    setPlacedOrder(response.data);
    setShowOrders(false);
    setPreview(null);
  } catch (err) {
    const detail = err.response?.data?.detail;
    setError(
      typeof detail === "string"
        ? detail
        : "Unable to retrieve order details."
    );
  }
}

async function cancelOrder(orderId) {
  const confirmed = window.confirm(
    "Are you sure you want to cancel this order?"
  );

  if (!confirmed) return;

  setError("");

  try {
    const response = await orderAPI.cancel(orderId);

    setPlacedOrder(response.data);
    await loadOrders();

    setNotice("Your order has been cancelled.");
  } catch (err) {
    const detail = err.response?.data?.detail;
    setError(
      typeof detail === "string"
        ? detail
        : "Unable to cancel this order."
    );
  }
}

function backToRestaurants() {
  setPreview(null);
  setPlacedOrder(null);
  setShowOrders(false);
  setSelectedRestaurant(null);
  setError("");
  setNotice("");
}

  if (!token) {
    return (
      <main className="auth-page">
        <div className="auth-card">
          <div className="brand">
            <span className="brand-icon">T</span>
            <span>Twiggy</span>
          </div>

          <h1>Welcome back</h1>
          <p className="muted">
            Sign in to discover great food around you.
          </p>

          <form onSubmit={handleLogin}>
            <label>Email address</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              required
            />

            <label>Password</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              required
            />

            {error && <p className="error">{error}</p>}

            <button className="primary-button" disabled={loading}>
              {loading ? "Signing in..." : "Sign in"}
            </button>
          </form>
        </div>
      </main>
    );
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-icon">T</span>
          <span>Twiggy</span>
        </div>

        <div className="user-section">
          <button
            className="cart-header-button"
            onClick={toggleCart}
          >
            🛒 Cart ({cart.item_count || 0})
          </button>

          <span>{profile?.full_name || "Customer"}</span>
          <button
              className="cart-header-button"
              onClick={openOrderHistory}
            >
              My Orders
          </button>

          <button className="outline-button" onClick={logout}>
            Logout
          </button>
        </div>
      </header>

      <main className="content">
        {preview && (
          <section className="checkout-section">
            <button className="back-button" onClick={() => setPreview(null)}>
              ← Back to browsing
            </button>
            <p className="eyebrow">CHECKOUT</p>
            <h1>Review your order</h1>
            <p className="muted">
              Check the details below before confirming your order.
            </p>

            <div className="checkout-card">
              <div className="checkout-address">
                <strong>Delivery address</strong>
                <p>
                  {typeof preview.delivery_address === "string"
                    ? preview.delivery_address
                    : preview.delivery_address?.formatted_address ||
                      preview.delivery_address?.address_line ||
                      preview.address?.formatted_address ||
                      preview.address?.address_line ||
                      "Address from your profile"}
                </p>
                {(preview.delivery_address?.city || preview.address?.city) && (
                  <p>{preview.delivery_address?.city || preview.address?.city}</p>
                )}
              </div>

              {preview.restaurant_name && (
                <h3>{preview.restaurant_name}</h3>
              )}

              <h3>Items</h3>
              {(preview.items || []).map((item, index) => (
                <div className="checkout-item" key={item.id || item.dish_id || index}>
                  <div>
                    <strong>{item.dish_name || item.name || "Dish"}</strong>
                    <p>Quantity: {item.quantity}</p>
                  </div>
                  <strong>
                    ₹{item.line_total ?? item.total_price ??
                      ((item.unit_price ?? item.price ?? 0) * (item.quantity ?? 1))}
                  </strong>
                </div>
              ))}

              <div className="checkout-total">
                <span>Subtotal</span>
                <strong>₹{preview.subtotal ?? 0}</strong>
              </div>
              {preview.delivery_fee != null && (
                <div className="checkout-total">
                  <span>Delivery fee</span>
                  <strong>₹{preview.delivery_fee}</strong>
                </div>
              )}
              <div className="checkout-total">
                <strong>Order total</strong>
                <strong>₹{preview.total ?? preview.total_amount ?? preview.subtotal ?? 0}</strong>
              </div>

              {preview.message && (
                <div className="confirmation-notice">
                  <p>{preview.message}</p>
                </div>
              )}
              {preview.requires_confirmation && (
                <div className="confirmation-notice">
                  <strong>Confirmation required</strong>
                  <p>Please explicitly confirm that you want to place this order.</p>
                </div>
              )}

              <button
                className="primary-button confirm-button"
                disabled={confirmingOrder}
                onClick={confirmAndPlaceOrder}
              >
                {confirmingOrder ? "Placing order..." : "Confirm and place order"}
              </button>
              <button
                className="outline-button full-width"
                onClick={() => setPreview(null)}
                disabled={confirmingOrder}
              >
                Cancel checkout
              </button>
            </div>
          </section>
        )}

        {placedOrder && (
          <section className="order-success-section">
            <div className="success-icon">✓</div>
            <p className="eyebrow">ORDER DETAILS</p>
            <h1>{placedOrder.status === "CANCELLED" ? "Order cancelled" : "Your order"}</h1>
            <div className="checkout-card">
              <div className="order-id">
                <span>Order ID</span>
                <strong>{placedOrder.order_id || placedOrder.id}</strong>
                <span className="order-status">{placedOrder.status || "Status unavailable"}</span>
              </div>

              {placedOrder.restaurant_name && <h3>{placedOrder.restaurant_name}</h3>}
              {(placedOrder.items || []).map((item, index) => (
                <div className="checkout-item" key={item.id || item.dish_id || index}>
                  <div>
                    <strong>{item.dish_name || item.name || "Dish"}</strong>
                    <p>Quantity: {item.quantity}</p>
                  </div>
                  <strong>₹{item.line_total ?? item.total_price ?? 0}</strong>
                </div>
              ))}
              <div className="checkout-total">
                <strong>Order total</strong>
                <strong>₹{placedOrder.total ?? placedOrder.total_amount ?? placedOrder.subtotal ?? 0}</strong>
              </div>

              <button
                className="primary-button full-width"
                onClick={() => trackOrder(placedOrder.order_id || placedOrder.id)}
              >
                Refresh order status
              </button>
              {["PLACED", "ACCEPTED"].includes(placedOrder.status) && (
                <button
                  className="cancel-order-button full-width"
                  onClick={() => cancelOrder(placedOrder.order_id || placedOrder.id)}
                >
                  Cancel order
                </button>
              )}
              <button className="outline-button full-width" onClick={backToRestaurants}>
                Back to restaurants
              </button>
            </div>
          </section>
        )}

        {showOrders && (
          <section className="orders-section">
            <button className="back-button" onClick={backToRestaurants}>
              ← Back to restaurants
            </button>
            <p className="eyebrow">ORDER HISTORY</p>
            <h1>My Orders</h1>

            {orders.length === 0 ? (
              <div className="empty-state">
                <h3>No orders yet</h3>
                <p>Your placed orders will appear here.</p>
              </div>
            ) : (
              <div className="orders-grid">
                {orders.map((order) => (
                  <article className="order-card" key={order.order_id || order.id}>
                    <div className="order-card-heading">
                      <h3>{order.restaurant_name || "Twiggy order"}</h3>
                      <span className="order-status">{order.status}</span>
                    </div>
                    <p className="muted">
                      Order ID: {order.order_id || order.id}
                    </p>
                    <p>
                      Order total: ₹{order.total ?? order.total_amount ?? order.subtotal ?? 0}
                    </p>
                    <button
                      className="primary-button full-width"
                      onClick={() => trackOrder(order.order_id || order.id)}
                    >
                      View order
                    </button>
                    {["PLACED", "ACCEPTED"].includes(order.status) && (
                      <button
                        className="cancel-order-button full-width"
                        onClick={() => cancelOrder(order.order_id || order.id)}
                      >
                        Cancel order
                      </button>
                    )}
                  </article>
                ))}
              </div>
            )}
          </section>
        )}

        {!preview && !placedOrder && !showOrders && (
          !selectedRestaurant ? (
          <>
            <section className="welcome-section">
              <p className="eyebrow">YOUR FOOD, YOUR WAY</p>
              <h1>Discover something delicious.</h1>
              <p className="muted">
                Find restaurants and dishes that match your preferences.
              </p>
            </section>

            <form
              className="search-panel"
              onSubmit={searchRestaurants}
            >
              <div className="field">
                <label>Delivery city</label>
                <input
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  placeholder="Enter city"
                  required
                />
              </div>

              <div className="field search-field">
                <label>Restaurant name</label>
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search restaurants..."
                />
              </div>

              <button className="primary-button" disabled={loading}>
                {loading ? "Searching..." : "Find food"}
              </button>
            </form>

            {profile && (
              <section className="preference-strip">
                <span>Diet: {profile.diet}</span>
                <span>Budget: ₹{profile.default_budget}</span>
                <span>
                  Allergens:{" "}
                  {profile.allergens?.length
                    ? profile.allergens.join(", ")
                    : "None declared"}
                </span>
              </section>
            )}

            <section className="restaurant-section">
              <div className="section-heading">
                <div>
                  <h2>Restaurants near you</h2>
                  <p className="muted">
                    {restaurants.length} restaurants found
                  </p>
                </div>
              </div>

              <div className="restaurant-grid">
                {restaurants.map((restaurant) => (
                  <article
                    className="restaurant-card clickable"
                    key={restaurant.id}
                    onClick={() => openRestaurant(restaurant)}
                  >
                    <div className="restaurant-placeholder">
                      <span>🍽️</span>
                    </div>

                    <div className="restaurant-info">
                      <div className="restaurant-title">
                        <h3>{restaurant.name}</h3>
                        <span className="rating">
                          ★ {restaurant.rating}
                        </span>
                      </div>

                      <p>{restaurant.cuisine}</p>
                      <p className="muted">
                        {restaurant.city} · Price band{" "}
                        {restaurant.price_band}
                      </p>

                      <div className="restaurant-footer">
                        <span
                          className={
                            restaurant.is_open ? "open" : "closed"
                          }
                        >
                          {restaurant.is_open ? "Open" : "Closed"}
                        </span>

                        {restaurant.delivery_eta_minutes != null && (
                          <span>
                            {restaurant.delivery_eta_minutes} min
                          </span>
                        )}
                      </div>

                      <button
                        className="primary-button menu-button"
                        disabled={!restaurant.is_open}
                        onClick={(e) => {
                          e.stopPropagation();
                          openRestaurant(restaurant);
                        }}
                      >
                        View menu
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            </section>
          </>
        ) : (
          <section className="menu-section">
            <button
              className="back-button"
              onClick={() => {
                setSelectedRestaurant(null);
                setMenu([]);
                setError("");
                setNotice("");
              }}
            >
              ← Back to restaurants
            </button>

            <div className="menu-heading">
              <div>
                <p className="eyebrow">RESTAURANT MENU</p>
                <h1>{selectedRestaurant.name}</h1>
                <p className="muted">
                  {selectedRestaurant.cuisine} ·{" "}
                  {selectedRestaurant.city} · ★{" "}
                  {selectedRestaurant.rating}
                </p>
              </div>
              <button
                className="primary-button"
                onClick={toggleCart}
              >
                🛒 View cart ({cart.item_count || 0})
              </button>
            </div>

            <form
              className="filter-panel"
              onSubmit={applyMenuFilters}
            >
              <div className="field">
                <label>Search dishes</label>
                <input
                  value={menuFilters.search}
                  onChange={(e) =>
                    setMenuFilters({
                      ...menuFilters,
                      search: e.target.value,
                    })
                  }
                  placeholder="e.g. Paneer"
                />
              </div>

              <div className="field">
                <label>Maximum price (₹)</label>
                <input
                  type="number"
                  min="0"
                  value={menuFilters.max_price}
                  onChange={(e) =>
                    setMenuFilters({
                      ...menuFilters,
                      max_price: e.target.value,
                    })
                  }
                  placeholder="Any price"
                />
              </div>

              <div className="field">
                <label>Maximum spice level</label>
                <select
                  value={menuFilters.max_spice_level}
                  onChange={(e) =>
                    setMenuFilters({
                      ...menuFilters,
                      max_spice_level: e.target.value,
                    })
                  }
                >
                  <option value="">Any level</option>
                  {[0, 1, 2, 3, 4, 5].map((level) => (
                    <option key={level} value={level}>
                      {level}
                    </option>
                  ))}
                </select>
              </div>

              <label className="jain-filter">
                <input
                  type="checkbox"
                  checked={menuFilters.jain_friendly}
                  onChange={(e) =>
                    setMenuFilters({
                      ...menuFilters,
                      jain_friendly: e.target.checked,
                    })
                  }
                />
                Jain-friendly only
              </label>

              <button className="primary-button" disabled={loading}>
                Apply filters
              </button>
            </form>

            <div className="menu-results-heading">
              <h2>Available dishes</h2>
              <span className="muted">
                {menu.length} dishes found
              </span>
            </div>

            <div className="dish-grid">
              {menu.map((dish) => (
                <article className="dish-card" key={dish.id}>
                  <div className="dish-placeholder">
                    {dish.veg_type === "veg"
                      ? "🥗"
                      : dish.veg_type === "egg"
                        ? "🥚"
                        : "🍗"}
                  </div>

                  <div className="dish-info">
                    <div className="dish-title">
                      <h3>{dish.name}</h3>
                      <strong>₹{dish.price}</strong>
                    </div>

                    <p className="muted">
                      {dish.veg_type} · Spice level {dish.spice_level}
                    </p>

                    <p className="dish-meta">
                      {dish.jain_friendly
                        ? "Jain friendly"
                        : "Not Jain friendly"}
                      {" · "}
                      {dish.prep_minutes} min
                    </p>

                    <p className="dish-meta">
                      Allergens:{" "}
                      {dish.allergens?.length
                        ? dish.allergens.join(", ")
                        : "None listed"}
                    </p>

                    <button
                      className="primary-button add-button"
                      disabled={loading || !selectedRestaurant.is_open}
                      onClick={() => addToCart(dish)}
                    >
                      + Add to cart
                    </button>
                  </div>
                </article>
              ))}
            </div>

            {!loading && menu.length === 0 && (
              <div className="empty-state">
                <h3>No matching dishes</h3>
                <p>Try changing your filters.</p>
              </div>
            )}
          </section>
          )
        )}

        {error && (
          <p className="error message">
            {typeof error === "string"
              ? error
              : "Something went wrong. Please try again."}
          </p>
        )}
        {notice && <p className="success-message">{notice}</p>}
      </main>

      {showCart && (
        <div
          className="cart-overlay"
          onClick={() => setShowCart(false)}
        >
          <aside
            className="cart-drawer"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="cart-heading">
              <h2>Your cart</h2>
              <button
                className="close-button"
                onClick={() => setShowCart(false)}
              >
                ✕
              </button>
            </div>

            {cart.items?.length === 0 ? (
              <div className="empty-state">
                <h3>Your cart is empty</h3>
                <p>Add some delicious dishes to get started.</p>
              </div>
            ) : (
              <>
                <div className="cart-items">
                  {cart.items.map((item) => (
                    <div className="cart-item" key={item.id}>
                      <div>
                        <h4>{item.dish_name}</h4>
                        <p className="muted">
                          {item.restaurant_name}
                        </p>
                        <strong>₹{item.line_total}</strong>
                      </div>

                      <div className="cart-actions">
                        <div className="quantity-control">
                          <button
                            onClick={() =>
                              updateQuantity(
                                item.id,
                                item.quantity - 1
                              )
                            }
                            disabled={item.quantity <= 1}
                          >
                            −
                          </button>
                          <span>{item.quantity}</span>
                          <button
                            onClick={() =>
                              updateQuantity(
                                item.id,
                                item.quantity + 1
                              )
                            }
                            disabled={item.quantity >= 99}
                          >
                            +
                          </button>
                        </div>

                        <button
                          className="remove-button"
                          onClick={() => removeCartItem(item.id)}
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                  ))}
                </div>

                <div className="cart-total">
                  <div>
                    <span>Subtotal</span>
                    <strong>₹{cart.subtotal}</strong>
                  </div>
                  <p className="muted small">
                    Delivery charges, if applicable, are not included.
                  </p>
                  <button
                    className="primary-button"
                    disabled={checkoutLoading || !cart.items?.length}
                    onClick={startCheckout}
                  >
                    {checkoutLoading ? "Preparing order..." : "Continue to checkout"}
                  </button>
                </div>
              </>
            )}
          </aside>
        </div>
      )}
      <div className="genie-widget">
        {showGenie && (
          <section className="genie-panel" aria-label="Genie AI chat">
            <div className="genie-header">
              <div>
                <strong>Genie AI</strong>
                <span>Your Twiggy food assistant</span>
              </div>
              <div className="genie-header-actions">
                <button
                  type="button"
                  className="genie-icon-button"
                  onClick={startNewGenieConversation}
                  title="Start a new conversation"
                  aria-label="Start a new conversation"
                >
                  ↻
                </button>
                <button
                  type="button"
                  className="genie-icon-button"
                  onClick={() => setShowGenie(false)}
                  title="Close Genie"
                  aria-label="Close Genie"
                >
                  ×
                </button>
              </div>
            </div>

            <div className="genie-messages" aria-live="polite">
              {genieMessages.map((item, index) => (
                <div
                  className={`genie-message ${item.role === "user" ? "genie-user-message" : "genie-assistant-message"}`}
                  key={`${index}-${item.role}`}
                >
                  {item.content}
                </div>
              ))}
              {genieLoading && (
                <div className="genie-message genie-assistant-message genie-typing">
                  Genie is thinking...
                </div>
              )}
            </div>

            <form
              className="genie-input-form"
              onSubmit={(event) => {
                event.preventDefault();
                sendGenieMessage();
              }}
            >
              <input
                value={genieInput}
                onChange={(event) => setGenieInput(event.target.value)}
                placeholder="Ask Genie what you'd like to eat..."
                aria-label="Message Genie"
                maxLength={5000}
                disabled={genieLoading}
              />
              <button
                type="submit"
                className="primary-button"
                disabled={genieLoading || !genieInput.trim()}
              >
                Send
              </button>
            </form>
            <p className="genie-hint">Genie can use your Twiggy profile and cart to assist with ordering.</p>
          </section>
        )}

        <button
          type="button"
          className="genie-launcher"
          onClick={() => setShowGenie((open) => !open)}
          aria-expanded={showGenie}
        >
          {showGenie ? "Close Genie" : "✨ Ask Genie"}
        </button>
      </div>
    </div>
  );
}

export default App;
