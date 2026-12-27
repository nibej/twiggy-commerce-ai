# Twiggy Commerce AI --- System Architecture

## 1. Overview

Twiggy Commerce AI is a restaurant discovery and ordering application
with a conversational assistant called Genie. It combines a React
frontend, a FastAPI backend, a PostgreSQL database hosted on Supabase,
and an MCP tool interface used by the Genie agent.

The application supports restaurant and menu discovery, dietary and
allergen-aware filtering, cart management, order preview and placement,
order tracking and cancellation, and natural-language interactions
through Genie.

## 2. High-Level Architecture

``` text
                         Users
                           |
                           v
              React + Vite Frontend
                   (Vercel hosting)
                           |
                     HTTPS / Axios
                           |
                           v
                FastAPI Backend API
                   (Render hosting)
                    /           \
                   /             \
          REST API routes       Genie endpoint
          (/api/...)            (/api/genie/chat)
              |                       |
              |                       v
              |                Genie Agent
              |                LangChain
              |                       |
              |                 Gemini 2.5 Flash
              |                       |
              |                 MCP client/tools
              |                       |
              |                       v
              |                MCP server (/mcp)
              |                       |
              +-----------+-----------+
                          |
                          v
                  SQLAlchemy ORM
                          |
                          v
                 Supabase PostgreSQL
```

The frontend communicates with the backend over HTTPS. The backend uses
SQLAlchemy to access Supabase PostgreSQL. Genie uses the language model
to interpret user requests and invoke application capabilities through
MCP tools.

## 3. Technology Stack

  -----------------------------------------------------------------------
  Layer                   Technology              Responsibility
  ----------------------- ----------------------- -----------------------
  Frontend                React, Vite, JavaScript User interface and
                                                  client-side
                                                  interactions

  UI routing              React Router            Navigation between
                                                  application views

  HTTP client             Axios                   Calls backend APIs and
                                                  attaches the
                                                  authentication token

  Backend                 Python, FastAPI         REST APIs, business
                                                  logic, validation and
                                                  application services

  Database access         SQLAlchemy              Database engine and ORM
                                                  access

  Database                Supabase PostgreSQL     Persistent application
                                                  data

  Authentication          JWT                     Authenticated API
                                                  access

  Conversational AI       LangChain               Agent orchestration and
                                                  model integration

  Language model          Google Gemini 2.5 Flash Natural-language
                                                  understanding and
                                                  response generation

  Tool interface          MCP (Streamable HTTP)   Exposes application
                                                  operations as tools for
                                                  the agent

  Backend hosting         Render                  Hosts the FastAPI
                                                  application

  Frontend hosting        Vercel                  Hosts the React
                                                  application
  -----------------------------------------------------------------------

## 4. Frontend Architecture

The frontend is a React application built with Vite.

Its main responsibilities are:

-   User registration and login.
-   Displaying and updating the user's profile.
-   Restaurant search and menu browsing.
-   Applying menu filters, including dietary and allergen preferences.
-   Adding dishes to the cart, viewing the cart, changing quantities and
    removing items.
-   Previewing and placing orders.
-   Viewing order history and tracking or cancelling eligible orders.
-   Providing the Genie conversational interface.

The Axios API client uses the `VITE_API_BASE_URL` environment variable
to determine the backend API base URL. Its authentication interceptor
attaches the JWT access token to authenticated requests.

The production frontend is deployed on Vercel. The backend must allow
the production frontend origin through its CORS configuration.

## 5. Backend Architecture

The backend is a FastAPI application deployed on Render.

It exposes REST endpoints for authentication, profiles, restaurant and
menu discovery, cart operations, order operations and Genie chat.
FastAPI also provides an OpenAPI schema and interactive API
documentation through `/openapi.json` and `/docs`.

The backend is responsible for:

-   Validating incoming requests.
-   Enforcing authentication and authorization.
-   Applying restaurant, menu, dietary and allergen filtering rules.
-   Managing cart contents.
-   Enforcing order-preview and order-placement rules.
-   Persisting application data through SQLAlchemy.
-   Providing MCP tools to the Genie agent.

The application reads configuration and secrets from environment
variables. Local environment files are excluded from version control;
production secrets are configured in the Render service environment.

## 6. Database and Persistence

Supabase hosts the PostgreSQL database. The FastAPI backend connects to
it through SQLAlchemy using the configured database connection string.

The database supports the application's user, restaurant, dish, cart and
order data. The supplied restaurant and dish catalog is seeded into the
database from the project data files.

The database connection string and other credentials must be supplied
through environment variables. They must not be committed to the public
repository.

## 7. Authentication and Request Security

The backend uses JWT-based authentication.

1.  A user registers or logs in through the authentication API.
2.  The backend validates the request and issues an access token.
3.  The frontend stores and sends the token with authenticated API
    requests.
4.  The backend validates the token before allowing access to protected
    operations.

The evaluation token endpoint creates a user from the submitted profile
and returns a bearer token for evaluation workflows.

Production configuration uses environment variables for the JWT signing
secret, database credentials and Google API key. These values should
remain outside source control.

## 8. Genie Conversational Agent

Genie provides a natural-language interface for restaurant discovery and
ordering.

The backend's Genie chat endpoint receives a user message and
conversation identifier. The agent uses LangChain with
`ChatGoogleGenerativeAI` and the configured Gemini model (currently
`gemini-2.5-flash`).

The agent can use MCP tools to perform application operations rather
than relying only on generated text. The available tool capabilities
include:

-   Retrieve the authenticated user's profile.
-   Search restaurants.
-   Retrieve a restaurant menu.
-   Add an item to the cart.
-   View and update the cart.
-   Remove an item from the cart.
-   Preview an order.
-   Place an order using a confirmation identifier.
-   Track an order.
-   Cancel an eligible order.

The MCP server is exposed through the `/mcp` Streamable HTTP endpoint.
The Genie agent uses the MCP tool interface to access the same
application capabilities that are available through the backend.

Conversation state is maintained in application memory. Consequently,
conversation context may be lost when the backend process restarts; it
is not a durable, database-backed conversation store.

## 9. Order Lifecycle and Business Rules

The order flow separates order preview from order placement.

``` text
User cart
   |
   v
Preview order
   |
   v
Confirmation ID generated
   |
   v
Place order with confirmation ID
   |
   v
Order created
   |
   +----> Track order
   |
   +----> Cancel order (if eligible)
```

The implementation applies the following safeguards:

-   An order must be previewed before it can be placed.
-   The preview produces a confirmation identifier required for
    placement.
-   The confirmation expires after 10 minutes.
-   A cart hash is checked so that changes to the cart after preview
    invalidate the earlier confirmation.
-   A checkout is restricted to items from one restaurant.
-   Orders above ₹2,000 require explicit high-value confirmation.
-   Cancellation is allowed only while the order is in `PLACED` or
    `ACCEPTED` status.

Order placement and lifecycle operations are simulated within the
application. The project does not integrate with a real payment gateway.

## 10. Deployment Architecture

  -----------------------------------------------------------------------
  Component               Hosting                 Configuration
  ----------------------- ----------------------- -----------------------
  React frontend          Vercel                  Project root:
                                                  `frontend`; Vite build
                                                  output: `dist`

  FastAPI backend         Render                  Project root:
                                                  `backend`; served with
                                                  Uvicorn

  PostgreSQL database     Supabase                Connection configured
                                                  through `DATABASE_URL`

  Gemini model access     Google AI API           API key and model
                                                  configured through
                                                  environment variables
  -----------------------------------------------------------------------

The frontend uses `VITE_API_BASE_URL` to call the deployed backend. The
backend's CORS allowlist must include the frontend's production domain.

The backend service is started with Uvicorn, binding to `0.0.0.0` and
the port supplied by the hosting platform.

## 11. Repository Layout

The repository is organized into frontend and backend application areas,
along with project data and documentation.

``` text
twiggy-commerce-ai/
├── backend/
│   ├── app/
│   │   ├── agent/       # Genie and language-model integration
│   │   ├── api/         # API route modules
│   │   ├── core/        # Configuration and database setup
│   │   └── ...          # Application modules
│   ├── data/            # Catalog and evaluation input data
│   ├── requirements.txt
│   └── .python-version
├── frontend/
│   ├── src/
│   │   ├── services/    # API client and service calls
│   │   └── ...          # React application components
│   └── package.json
├── README.md
└── ARCHITECTURE.md
```

The tree above highlights the main areas; individual modules may vary as
the implementation evolves.

## 12. Operational Notes and Known Limitations

-   The Render free service may spin down after inactivity, so the first
    request after an idle period can take longer while the service
    starts.
-   Genie conversation state is held in memory and is not preserved
    across backend restarts.
-   Order processing is a simulation; no real payment is collected.
-   Production availability depends on the configured hosting services,
    database connectivity and external Gemini API access.
-   Secrets and environment-specific configuration must be managed
    through deployment environment variables, not committed to Git.

## 13. Local Development

Run the backend and frontend in their respective directories using the
dependencies and commands documented in the project README.

Configure the required backend environment variables (database URL, JWT
secret and Google API key/model settings) and the frontend
`VITE_API_BASE_URL` before starting the applications locally.

For API exploration and manual testing, use the FastAPI Swagger UI at
`/docs`.
