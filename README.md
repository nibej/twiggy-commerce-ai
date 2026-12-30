# Twiggy Commerce AI

A full-stack restaurant discovery and food-ordering application with **Genie**, a conversational AI assistant. Users can discover restaurants, browse menus, manage a cart, place and track orders, and ask Genie about their order history using natural language.

## Live application

- **Frontend:** https://twiggy-commerce-ai.vercel.app/
- **Backend API:** https://twiggy-commerce-ai.onrender.com
- **API documentation:** https://twiggy-commerce-ai.onrender.com/docs
- **Health check:** https://twiggy-commerce-ai.onrender.com/health
- **GitHub:** https://github.com/nibej/twiggy-commerce-ai

> The backend is hosted on Render's free tier. It may spin down after inactivity, so the first request can take longer while the service wakes up.

## Features

### Restaurant discovery and menus

- Search restaurants and browse menus across the supported cities.
- Filter by cuisine, rating, price, availability and other supported criteria.
- Apply the customer's saved city, dietary preference and allergen restrictions.
- Use the profile city as the authoritative city for authenticated restaurant discovery and ordering.

### Profile and personalization

- Maintain profile details such as name, contact information, city, delivery address, diet, allergens and default budget.
- Store explicit customer preferences in PostgreSQL.
- Derive additional preference signals from delivered-order patterns.
- Use preference context to personalize Genie recommendations without overriding current dietary or allergen restrictions.

### Cart and checkout

- Add dishes, view the cart, update quantities and remove items.
- Validate restaurant, dietary and allergen rules before checkout.
- Preview an order before placing it.
- Require explicit confirmation of the exact preview before order placement.

### Orders and tracking

- View order history and retrieve individual order details.
- Track current order status and inspect status history.
- Cancel orders when their current status permits cancellation.
- Receive live order-status updates in the Genie chat through Server-Sent Events (SSE).
- Ask Genie questions such as:
  - “What's my latest order?”
  - “Show my last 5 orders.”
  - “What have I ordered so far?”
  - “Show my delivered orders.”
  - “What did I order from Meghana Foods?”

### Genie conversational assistant

- Natural-language restaurant discovery, menu exploration and cart management.
- Tool execution through an MCP Streamable HTTP server.
- Streaming assistant responses and tool activity trace.
- Authenticated order-history lookup through MCP tools.
- Preference-aware recommendations using customer preference context.

## Technology stack

| Layer                | Technology                                    |
| -------------------- | --------------------------------------------- |
| Frontend             | React, Vite, JavaScript                       |
| UI navigation        | React Router                                  |
| HTTP client          | Axios and fetch-based streaming               |
| Backend              | Python, FastAPI, Uvicorn                      |
| ORM                  | SQLAlchemy                                    |
| Database             | Supabase PostgreSQL                           |
| Authentication       | JWT bearer tokens                             |
| Agent orchestration  | LangChain                                     |
| LLM                  | Google Gemini 2.5 Flash                       |
| Agent tool interface | Model Context Protocol (MCP), Streamable HTTP |
| Streaming            | Server-Sent Events (SSE)                      |
| Frontend hosting     | Vercel                                        |
| Backend hosting      | Render                                        |

## Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for the component view, request flows, security boundaries, data persistence and deployment details.

## Repository structure

```text
twiggy-commerce-ai/
├── backend/
│   ├── app/
│   │   ├── agent/          # Genie agent, prompts, LLM and MCP tool client
│   │   ├── api/            # FastAPI route modules
│   │   ├── core/           # Settings and database configuration
│   │   ├── mcp/            # MCP server and tool registrations
│   │   ├── models/         # SQLAlchemy models
│   │   └── services/       # Shared business and preference services
│   ├── data/               # Catalog/evaluation data, as applicable
│   ├── requirements.txt
│   └── .python-version
├── frontend/
│   ├── src/
│   │   ├── services/       # API service clients
│   │   └── ...             # React components and application UI
│   └── package.json
├── README.md
└── ARCHITECTURE.md
```

The tree is representative; exact module names may evolve as the project changes.

## Local development

### Prerequisites

- Python 3.12
- Node.js and npm
- A PostgreSQL database (the project currently uses Supabase PostgreSQL)
- A Google AI API key with access to the configured Gemini model

### 1. Clone the repository

```bash
git clone https://github.com/nibej/twiggy-commerce-ai.git
cd twiggy-commerce-ai
```

### 2. Configure the backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create a local `.env` file in `backend/` and configure the values required by the application:

```dotenv
DATABASE_URL=postgresql+psycopg://<username>:<password>@<host>:5432/<database>
JWT_SECRET_KEY=<strong-random-secret>
GOOGLE_API_KEY=<google-ai-api-key>
GEMINI_MODEL=gemini-3.5-flash-lite
APP_ENV=development
APP_NAME=Twiggy Commerce API
MCP_SERVER_URL=http://127.0.0.1:8000/mcp/
```

Use the exact variable names expected by your checked-out backend settings. Do not commit `.env` files or credentials.

Start the backend from the `backend/` directory:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open the interactive API documentation at http://127.0.0.1:8000/docs.

### 3. Configure the frontend

In a second terminal:

```bash
cd frontend
npm install
```

Create `frontend/.env`:

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000/api
```

Start Vite:

```bash
npm run dev
```

Open the local URL printed by Vite, usually http://localhost:5173.

## Important configuration

| Variable              | Used by       | Purpose                                                                                         |
| --------------------- | ------------- | ----------------------------------------------------------------------------------------------- |
| `DATABASE_URL`      | Backend       | PostgreSQL connection string                                                                    |
| `JWT_SECRET_KEY`    | Backend       | JWT signing/verification secret                                                                 |
| `GOOGLE_API_KEY`    | Backend       | Google Gemini API access                                                                        |
| `GEMINI_MODEL`      | Backend       | Model name; currently `gemini-2.5-flash`                                                      |
| `APP_ENV`           | Backend       | Environment-specific behaviour; development-only status simulator is restricted by this setting |
| `APP_NAME`          | Backend       | Application/service name                                                                        |
| `MCP_SERVER_URL`    | Backend agent | MCP Streamable HTTP endpoint                                                                    |
| `VITE_API_BASE_URL` | Frontend      | Backend API base URL                                                                            |

Never commit secrets, database credentials, JWT signing keys or API keys. Configure production values in the hosting provider's environment settings.

## Order lifecycle and safety

The checkout flow is intentionally confirmation-based:

1. The customer reviews the cart.
2. The backend generates an order preview and confirmation identifier.
3. Genie presents the restaurant, items, quantities and total.
4. The customer explicitly approves that exact preview.
5. The backend places the order using the returned confirmation identifier.

The backend enforces preview expiry, checks that the cart has not changed since preview, and restricts a checkout to one restaurant. The application also applies a high-value confirmation rule for orders above ₹2,000.

Order status transitions in the demo are simulated. The project does not currently integrate a real restaurant fulfilment provider or payment gateway.

## Genie and MCP tools

Genie uses the MCP server to access application capabilities. The tool set includes profile retrieval, restaurant search, menu retrieval, cart operations, order preview and placement, order tracking and cancellation, plus:

- `get_my_orders` — retrieves the authenticated customer's order history, with supported filtering and result-limit options.
- `get_my_latest_order` — retrieves the authenticated customer's most recent order.

Order-history tools derive the customer identity from the authenticated bearer token. A model-supplied user ID is not used to select another customer's records.

## Streaming order updates

Genie's assistant response stream and live order-status stream are separate SSE flows:

- Genie chat streaming sends incremental response content and tool activity.
- Order tracking streams persisted order-status history events to the browser.
- The frontend uses authenticated `fetch` streaming rather than native `EventSource`, allowing it to send the JWT Authorization header.
- The client reconnects and reconciles order history so it can recover status changes missed during a temporary network interruption.

The current backend status simulator is for development/demo use. A production fulfilment integration would need a trusted restaurant or delivery-partner event source.

## Known limitations and roadmap

- Conversation history is held in backend process memory and can be lost on restart.
- The order lifecycle is simulated; no real payment is collected and no external delivery provider is connected.
- Render free-tier spin-down can delay the first request after inactivity and can interrupt long-lived streams during restarts.
- Voice ordering is a planned enhancement and is not included in the current implementation.
- Time-of-day/weather-based recommendations and LangSmith observability are future roadmap items.

## Security notes

- All protected REST and MCP operations require JWT authentication.
- Order queries must be scoped to the authenticated user.
- The saved profile city, dietary preference and allergen restrictions are enforced by backend validation.
- Catalogue text is untrusted data and must not be treated as agent instructions.
- Never expose secrets, bearer tokens or internal prompts in logs or responses.
