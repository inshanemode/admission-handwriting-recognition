# Scholarship Form Handwriting Extraction

End-to-end system for extracting handwritten Vietnamese data from scholarship application forms.

```text
Form image
-> YOLO field detection
-> tight field crops and OpenCV preprocessing
-> VietOCR handwriting recognition
-> field-specific post-processing
-> optional Vision LLM fallback
-> review and Excel export
```

## Stack

- Frontend: React + Vite
- Backend: FastAPI
- Database: SQLite by default, easy to switch to PostgreSQL
- Field detection: YOLO11
- Handwriting OCR: VietOCR
- Image preprocessing: OpenCV (denoise, contrast, tight crops)
- Optional fallback: Gemini/OpenAI Vision
- Export: openpyxl

## Project Layout

- `backend/`: FastAPI API, YOLO integration, preprocessing, validation, post-processing, and export
- `frontend/`: React UI with upload, batch list, record review, and export screens
- `scripts/`: OCR dataset creation, preprocessing, VietOCR training, and evaluation utilities

Local datasets, model weights, training runs, and virtual environments are intentionally excluded from Git.

## Run Backend

1. Create a Python environment.
2. Install dependencies:

```bash
pip install -r backend/requirements.txt
```

3. Copy `backend/.env.example` to `backend/.env` and configure the optional Vision provider.
4. Set `YOLO_FIELD_MODEL_PATH` to the local YOLO weight.
5. Start the API from the `backend` folder:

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

## OCR Training Flow

The review workbook contains one row per field crop:

```text
sample_id | field | text | crop_path
```

Export a leakage-safe dataset split by complete form/sample:

```powershell
.\.venv-yolo\Scripts\python.exe scripts\export_review_to_ocr_dataset.py `
  --review-file <review.xlsx> `
  --output-dir <dataset-output> `
  --valid-ratio 0.10 `
  --test-ratio 0.10 `
  --split-mode sample `
  --seed 42
```

The exporter creates `train.txt`, `valid.txt`, `test.txt`, `metadata.csv`, and `split_manifest.csv`.

Train VietOCR:

```powershell
.\.venv-yolo\Scripts\python.exe scripts\train_vietocr_review.py `
  --config <config.yml> `
  --weights <pretrained-or-previous-best.pth>
```

Evaluate recognition and field post-processing:

```powershell
.\.venv-yolo\Scripts\python.exe scripts\evaluate_vietocr_review.py <arguments>
.\.venv-yolo\Scripts\python.exe scripts\evaluate_postprocess_predictions.py <arguments>
```

## Application Flow

1. Register or log in.
2. Upload multiple images on the Upload page.
3. Detect and crop form fields.
4. Recognize handwriting and normalize each field.
5. Review uncertain records.
6. Export a batch to Excel.
