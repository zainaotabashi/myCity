# myCity PWA (React + Vite)

    npm install
    npm run dev                 # http://localhost:5173 (already in your CORS list)

Backend: `uvicorn backend.main:app --reload` (port 8000). Change it with `VITE_API_URL` in `.env`.

Test the PWA (service worker only runs in production builds):

    npm run build && npm run preview

Then open http://localhost:5173 in Chrome and use the install icon in the address bar.
