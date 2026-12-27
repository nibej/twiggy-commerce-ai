import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api",
  headers: {
    "Content-Type": "application/json",
  },
});

// Attach JWT automatically to authenticated requests.
api.interceptors.request.use((config) => {
  const token = localStorage.getItem("twiggy_token");

  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }

  return config;
});

export const authAPI = {
  login: (data) => api.post("/auth/login", data),
  register: (data) => api.post("/auth/register", data),
  getProfile: () => api.get("/profile"),
  updateProfile: (data) => api.put("/profile", data),
};

export const restaurantAPI = {
  search: (params) => api.get("/restaurants", { params }),
  getMenu: (restaurantId, params = {}) =>
    api.get(`/restaurants/${restaurantId}/menu`, { params }),
};

export const cartAPI = {
  get: () => api.get("/cart"),
  add: (dish_id, quantity = 1) =>
    api.post("/cart/items", { dish_id, quantity }),
  update: (itemId, quantity) =>
    api.put(`/cart/items/${itemId}`, { quantity }),
  remove: (itemId) => api.delete(`/cart/items/${itemId}`),
};

export const orderAPI = {
  preview: () => api.post("/orders/preview"),
  place: (confirmation_id) =>
    api.post("/orders/place", { confirmation_id }),
  list: () => api.get("/orders"),
  track: (orderId) => api.get(`/orders/${orderId}`),
  cancel: (orderId) => api.post(`/orders/${orderId}/cancel`),
};

export const genieAPI = {
  chat: (message, conversation_id) =>
    api.post("/genie/chat", { message, conversation_id }),
};

export default api;