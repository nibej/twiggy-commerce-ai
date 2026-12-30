import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api",
  headers: {
    "Content-Type": "application/json",
  },
});

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api";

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

  history: (orderId) =>
    api.get(`/orders/${orderId}/history`),

  streamStatus: async (orderId, onEvent, signal, lastEventId = null) => {
    const token = localStorage.getItem("twiggy_token");
    const headers = {
      Authorization: `Bearer ${token}`,
    };

    // Resume the stream from the last event the client successfully processed.
    if (lastEventId) {
      headers["Last-Event-ID"] = lastEventId;
    }

    const response = await fetch(
      `${API_BASE_URL}/orders/${orderId}/stream`,
      {
        headers,
        signal,
      }
    );

    if (!response.ok) {
      let detail = "Unable to connect to live order tracking.";

      try {
        const errorData = await response.json();
        detail = errorData.detail || detail;
      } catch {
        // Keep the default error message.
      }

      throw new Error(
        typeof detail === "string"
          ? detail
          : JSON.stringify(detail)
      );
    }

    if (!response.body) {
      throw new Error("Streaming response is not supported.");
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    function processEvent(rawEvent) {
      let eventName = "message";
      let eventId = null;
      const dataLines = [];

      for (const line of rawEvent.split(/\r?\n/)) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("id:")) {
          eventId = line.slice(3).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trimStart());
        }
      }

      if (dataLines.length === 0) return;

      const data = JSON.parse(dataLines.join("\n"));

      onEvent({
        event: eventName,
        id: eventId,
        data,
      });
    }

    try {
      while (true) {
        const { value, done } = await reader.read();

        if (done) break;

        buffer += decoder.decode(value, { stream: true });

        const events = buffer.split(/\r?\n\r?\n/);
        buffer = events.pop() || "";

        for (const rawEvent of events) {
          processEvent(rawEvent);
        }
      }

      buffer += decoder.decode();

      if (buffer.trim()) {
        processEvent(buffer);
      }
    } finally {
      reader.releaseLock();
    }
  },
};


export const genieAPI = {
  chat: (message, conversation_id) =>
    api.post("/genie/chat", { message, conversation_id }),

  streamChat: async (
    message,
    conversation_id,
    onEvent,
    signal
  ) => {
    const token = localStorage.getItem("twiggy_token");

    const response = await fetch(
      `${API_BASE_URL}/genie/chat/stream`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          message,
          conversation_id,
        }),
        signal,
      }
    );

    if (!response.ok) {
      let detail = "Unable to connect to Genie.";

      try {
        const errorData = await response.json();
        detail = errorData.detail || detail;
      } catch {
        // Keep the default error message.
      }

      throw new Error(
        typeof detail === "string" ? detail : JSON.stringify(detail)
      );
    }

    if (!response.body) {
      throw new Error("Streaming response is not supported.");
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();

    let buffer = "";

    function processEvent(rawEvent) {
      let eventName = "message";
      const dataLines = [];

      for (const line of rawEvent.split(/\r?\n/)) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trimStart());
        }
      }

      if (dataLines.length === 0) return;

      const data = JSON.parse(dataLines.join("\n"));

      onEvent({
        event: eventName,
        data,
      });
    }

    try {
      while (true) {
        const { value, done } = await reader.read();

        if (done) break;

        buffer += decoder.decode(value, { stream: true });

        const events = buffer.split(/\r?\n\r?\n/);
        buffer = events.pop() || "";

        for (const rawEvent of events) {
          processEvent(rawEvent);
        }
      }

      buffer += decoder.decode();

      if (buffer.trim()) {
        processEvent(buffer);
      }
    } finally {
      reader.releaseLock();
    }
  },
};


export default api;