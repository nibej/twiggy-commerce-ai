# Twiggy Commerce AI — System Architecture

## 1. Overview

Twiggy Commerce AI is a full-stack restaurant discovery and food-ordering application with a conversational assistant named **Genie**. The current deployment uses a React/Vite frontend on Vercel, a FastAPI backend on Render, Supabase PostgreSQL for persistent data, LangChain for agent orchestration, Google Gemini 2.5 Flash as the language model, and an MCP Streamable HTTP server for agent-to-application tool execution.

The application supports restaurant and menu discovery, profile-based dietary and allergen controls, cart management, order preview and placement, order history, order tracking, cancellation, streaming Genie responses and live order-status updates in chat.

## 2. High-level architecture

```text
                           Customer
                              |
                              v
                    React + Vite frontend
                         (Vercel)
                              |
                   HTTPS / Axios / fetch
                              |
                              v
                    FastAPI application
                         (Render)
                 _____________|________________
                |              |               |
                v              v               v
          REST API routes   Genie API       Order SSE API
          /api/...          /api/genie/...  /api/orders/{id}/stream
                |              |
                |              v
                |         Genie agent
                |          (LangChain)
                |              |
                |         Gemini 2.5 Flash
                |              |
                |          MCP client
                |              |
                |              v
                |         MCP server
                |           /mcp
                |              |
                +--------------+
                       |
                       v
                 SQLAlchemy ORM
                       |
                       v
                Supabase PostgreSQL
```

The frontend calls the FastAPI backend over HTTPS. REST routes and MCP tools use the same application data and business rules. Genie interprets the customer's request and invokes MCP tools when it needs actual restaurant, menu, cart or order information. PostgreSQL remains the source of truth for transactional records, including order history and status history.

## 3. Technology stack

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | React, Vite, JavaScript | User interface |
| Navigation | React Router | Client-side navigation |
| HTTP | Axios and fetch | REST requests and authenticated streaming |
| Backend | Python, FastAPI, Uvicorn | APIs, validation and business logic |
| Persistence | SQLAlchemy | ORM and database access |
| Database | Supabase PostgreSQL | Users, catalogue, carts, orders and preferences |
| Authentication | JWT bearer tokens | Authenticated access |
| Agent orchestration | LangChain | Agent execution and tool orchestration |
| Language model | Google Gemini 2.5 Flash | Natural-language understanding and generation |
| Tool protocol | MCP Streamable HTTP | Exposes application operations to Genie |
| Streaming | Server-Sent Events | Incremental Genie responses and order-status events |
| Frontend hosting | Vercel | Production frontend |
| Backend hosting | Render | FastAPI service |

## 4. Frontend architecture

The frontend is a React application built with Vite. Its responsibilities include:

- Registration, login and authenticated application access.
- Profile display and editing.
- Restaurant discovery and menu browsing.
- Dietary and allergen-aware menu presentation.
- Cart operations and checkout preview.
- Order history, order details and order tracking.
- Genie chat, streamed responses and tool activity trace.
- Displaying live order-status updates in the chat interface.

The API service layer uses `VITE_API_BASE_URL` to locate the backend. Authenticated requests attach the JWT bearer token. The order-status stream uses `fetch` with an Authorization header because native browser `EventSource` does not support custom request headers.

Production frontend origin: `https://twiggy-commerce-ai.vercel.app/`.

## 5. Backend architecture

FastAPI hosts the REST API, Genie endpoints and MCP server. The backend is responsible for:

- Request validation and JWT authentication.
- User profile operations.
- Restaurant and menu search.
- City, diet and allergen enforcement.
- Cart management and checkout validation.
- Order creation, history, status and cancellation.
- Genie agent execution and streaming.
- MCP tool registration and execution.
- Database access through SQLAlchemy.

The production backend is hosted at `https://twiggy-commerce-ai.onrender.com`. Swagger UI is available at `/docs`, and the OpenAPI schema at `/openapi.json`.

### Main backend areas

```text
backend/app/
├── agent/       # Genie agent, LLM integration, prompts and MCP client
├── api/         # FastAPI route modules
├── core/        # Settings, database engine and session configuration
├── mcp/         # MCP server and tool definitions
├── models/      # SQLAlchemy models
└── services/    # Shared business logic and preference services
```

The exact module layout may include additional files and can evolve.

## 6. Database and persistence

Supabase hosts the PostgreSQL database. FastAPI connects using SQLAlchemy and the `DATABASE_URL` environment variable.

The database stores application entities including:

- Users and user profiles.
- Restaurants and dishes.
- Carts and cart items.
- Orders and order items.
- Order confirmations.
- Order status history.
- Customer preferences.

### Order data model

An order belongs to a user and a restaurant. Its order items preserve the purchased dish name, quantity and unit price. Preserving the name and price on the order item means historical order details do not rely on the current menu name or price.

`OrderStatusHistory` stores status transitions, including the previous status, new status, note and timestamp. This history is used by the order-history API and the SSE tracking endpoint.

### Customer preference data

Explicit preferences are stored separately from inferred historical patterns. Historical order patterns are derived from delivered orders and are recommendation signals, not verified customer instructions. Preference context must never override the current profile's diet, allergen restrictions or the customer's current request.

## 7. Authentication and authorization

The backend uses JWT bearer authentication.

1. A customer registers or logs in.
2. The backend issues an access token.
3. The frontend attaches the token to protected REST requests.
4. The MCP client supplies the same token in the MCP Authorization header.
5. Backend dependencies or MCP authentication logic validate the token and resolve the authenticated user.

Order history and individual order queries are scoped to the authenticated user's ID. The LLM must not choose a customer ID to retrieve another user's records; identity is derived from the validated token.

The evaluation token endpoint supports evaluation workflows by creating a user from a supplied profile and returning a bearer token.

Secrets and credentials are supplied through environment variables and hosting-provider configuration. They must not be committed to source control.

## 8. Genie conversational agent

Genie provides a natural-language interface over the application's commerce capabilities.

The Genie endpoint receives a message, access token and conversation identifier. The agent uses LangChain and the configured `ChatGoogleGenerativeAI` model, currently `gemini-2.5-flash`.

### Agent execution

1. The user sends a message through the chat UI.
2. The backend obtains or creates the conversation's agent instance.
3. The agent receives conversation context and the current preference context.
4. When real application data or an action is needed, the agent invokes an MCP tool.
5. The MCP server validates the bearer token and executes the corresponding backend operation.
6. Tool results are returned to the agent.
7. Genie generates a response based on the tool result and conversation context.

The agent must not invent restaurant names, menu items, prices, order IDs or order statuses. It must inspect tool results before reporting an operation as successful.

### MCP tool capabilities

The MCP server exposes tools for:

- Profile retrieval.
- Restaurant search and menu retrieval.
- Add to cart, view cart, update cart item and remove from cart.
- Order preview and order placement.
- Track order and cancel order.
- `get_my_orders` for the authenticated user's order history.
- `get_my_latest_order` for the authenticated user's most recent order.

The order-history tools query persisted order records. They return data for the user represented by the validated MCP bearer token. They do not depend on the LLM's conversation memory.

The MCP server is mounted at `/mcp` and uses Streamable HTTP.

### Conversation state

Conversation messages and agent instances are currently held in backend process memory. This allows multi-turn conversations while the process remains alive, but the state is not a durable conversation store and may be lost when the service restarts or scales across independent processes.

## 9. Order lifecycle and business rules

### Checkout flow

```text
Customer cart
     |
     v
preview_order
     |
     v
Backend validates cart and creates confirmation
     |
     v
Genie presents restaurant, items, quantities and total
     |
     v
Customer explicitly approves the exact preview
     |
     v
place_order(confirmation_id)
     |
     v
Order and order items persisted
```

Key safeguards:

- An order must be previewed before placement.
- The preview generates a confirmation identifier.
- The confirmation expires after 10 minutes.
- A cart hash detects changes made after preview; a changed cart requires a new preview.
- A checkout is restricted to items from one restaurant.
- The customer must explicitly approve the exact preview before placement.
- Orders above ₹2,000 require explicit high-value confirmation.
- The backend validates saved city, dietary and allergen restrictions during relevant commerce operations.

### Order history

The REST API supports listing the authenticated customer's orders and retrieving an individual order. Genie exposes order-history access through `get_my_orders` and `get_my_latest_order`.

Order data is retrieved from PostgreSQL. Historical item names and prices are taken from `OrderItem` snapshots, while the current order status is read from the order record.

### Order status lifecycle

The demo lifecycle supports these transitions:

```text
PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
   |
   +-> CANCELLED (when cancellation rules permit)
```

Cancellation is permitted only while the order is in `PLACED` or `ACCEPTED` status. The development status simulator permits controlled transitions for testing. It is not a production restaurant or delivery-partner integration.

No real payment gateway or external fulfilment provider is currently connected.

## 10. Streaming architecture

Two separate SSE flows are used.

### 10.1 Genie response streaming

The Genie streaming endpoint emits events for:

- `tool_start` — a tool is starting.
- `tool_end` — a tool has completed.
- `token` — incremental assistant response content.
- `done` — the agent turn is complete.
- `error` — a safe error message is returned.

The frontend reads the stream and updates the assistant response and tool trace incrementally.

### 10.2 Live order-status streaming

The order stream endpoint is:

```text
GET /api/orders/{order_id}/stream
```

The flow is:

1. The browser requests the stream with its JWT bearer token.
2. The backend verifies that the order belongs to the authenticated user.
3. The backend sends the current status and then polls persisted order-status history for new events.
4. New status events are emitted as SSE messages.
5. The frontend updates the order timeline and posts status notifications into the Genie chat.
6. On a temporary disconnect, the frontend reconnects and reconciles status history to recover missed updates.

The endpoint accepts `Last-Event-ID` to resume from a previously received history event. The frontend uses fetch-based streaming to include the Authorization header.

The current implementation uses database polling. SSE transports status changes; it does not itself create or advance them. The development simulator or a future trusted fulfilment integration is responsible for changing order status in the database.

## 11. Deployment architecture

| Component | Provider | Configuration |
|---|---|---|
| React frontend | Vercel | Project root `frontend`; Vite build output `dist` |
| FastAPI backend | Render | Project root `backend`; Uvicorn start command |
| PostgreSQL | Supabase | Connection through `DATABASE_URL` |
| LLM | Google AI API | API key and model configured in backend environment |

### Production endpoints

- Frontend: `https://twiggy-commerce-ai.vercel.app/`
- Backend: `https://twiggy-commerce-ai.onrender.com`
- Swagger: `https://twiggy-commerce-ai.onrender.com/docs`
- MCP: `https://twiggy-commerce-ai.onrender.com/mcp/`

The frontend's production origin must be included in the backend CORS allowlist. The backend binds to `0.0.0.0` and the port supplied by Render.

### Environment configuration

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection |
| `JWT_SECRET_KEY` | JWT signing and verification |
| `GOOGLE_API_KEY` | Gemini API access |
| `GEMINI_MODEL` | Configured model name |
| `APP_ENV` | Environment-specific behaviour |
| `APP_NAME` | Service name |
| `MCP_SERVER_URL` | MCP endpoint used by the agent |
| `VITE_API_BASE_URL` | Backend API base URL used by Vite |

Never store production secrets in Git.

## 12. Operational limitations and future work

Current limitations:

- Render's free service can spin down after inactivity. The first request may have cold-start delay.
- Service restarts can interrupt active SSE connections; the frontend reconnect/reconciliation logic reduces the impact but cannot prevent service downtime.
- Genie conversation state is in process memory and is not durable across restarts.
- Order status changes are simulated; there is no live restaurant or delivery-partner event source.
- No real payment gateway is integrated.
- Voice ordering is not yet implemented.

Planned enhancements include voice input/output, contextual recommendations using time-of-day and weather information, and LLM observability with LangSmith. These are roadmap items, not current production capabilities.

## 13. Local development

1. Use Python 3.12 and Node.js/npm.
2. Configure backend environment variables, including database URL, JWT secret and Google API key.
3. Install backend dependencies from `backend/requirements.txt`.
4. Run FastAPI with Uvicorn from the backend directory.
5. Install frontend dependencies with `npm install`.
6. Set `VITE_API_BASE_URL` to the local backend API base URL.
7. Run the Vite development server with `npm run dev`.

Use the repository README for the command sequence and environment-variable examples. FastAPI's `/docs` endpoint provides interactive REST API testing.
