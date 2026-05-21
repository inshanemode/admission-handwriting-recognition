# Scholarship Form Extraction MVP

Web app demo for uploading scholarship form images, extracting structured data with a Vision LLM, reviewing records, and exporting Excel batches.

## Stack

- Frontend: React + Vite
- Backend: FastAPI
- Database: SQLite by default, easy to switch to PostgreSQL
- Image preprocessing: OpenCV
- Export: openpyxl

## Project Layout

- `backend/`: FastAPI API, models, preprocessing, extraction, and export flow
- `frontend/`: React UI with upload, batch list, record review, and export screens

## Run Backend

1. Create a Python environment and install dependencies from `backend/requirements.txt`.
2. Start the API from the `backend` folder:

```bash
uvicorn app.main:app --reload
```

The API serves media files from `/media` and exposes routes under `/api`.

## Run Frontend

1. Install dependencies in `frontend`.
2. Start the dev server:

```bash
npm run dev
```

Set `VITE_API_URL` if the backend is not running on `http://localhost:8000`.

## Demo Flow

1. Register or log in.
2. Upload multiple images on the Upload page.
3. Review extracted records in the table or detail screen.
4. Edit fields that need correction.
5. Export a batch to Excel.
