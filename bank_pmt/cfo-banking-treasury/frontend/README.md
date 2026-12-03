# Treasury Data Hub – React UI

React frontend for the CFO Treasury Executive Dashboard. Layout and design follow the reference app (Treasury-Data-Hub-Databricks).

## Stack

- **Vite** + **React 18** + **TypeScript**
- **Tailwind CSS** (design tokens from reference)
- **Recharts** for charts
- **SWR** for data fetching
- **lucide-react** for icons

## Development

```bash
cd frontend
npm install
npm run dev
```

Runs at http://localhost:5173 and proxies `/api` to the Flask backend (default http://localhost:8080). Start the Flask app in another terminal:

```bash
cd ..
python -m flask run --port 8080
# or: python app.py
```

## Build

```bash
npm run build
```

Output is in `frontend/dist`. When this folder exists, the Flask app serves the React build at `/` and continues to serve `/api/dashboard` and `/api/genie/ask` unchanged.

## Data flow

- **Dashboard data:** `GET /api/dashboard` → `adaptFlaskToDashboard()` in `src/lib/api.ts` → React components.
- **Genie chat:** `POST /api/genie/ask` from `ConversationPage` via `askGenie()` in `src/lib/api.ts`.

Backend datasets, synthetic mock data (`backend_mock.py`), and Genie integration remain in the Flask app and are unchanged.
