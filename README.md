# GitHub Resume Builder

Generate a professional PDF resume from any GitHub profile using FastAPI + React + Gemini AI.

## Features

- Fetches GitHub profile, repos, and READMEs
- Uses Gemini AI to summarize projects
- Generates a clean PDF resume

## Setup

### Backend

1. Install [wkhtmltopdf](https://wkhtmltopdf.org/downloads.html)
2. Create a `.env` file in `backend/` based on `.env.example`:
   ```
   GITHUB_TOKEN=your_github_token
   GEMINI_API_KEY=your_gemini_api_key
   WKHTMLTOPDF_PATH=C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe
   ```
3. Install dependencies and run:
   ```bash
   pip install -r requirements.txt
   uvicorn main:app --reload
   ```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Then open `http://localhost:5173`, enter a GitHub username, and download the resume.

## Environment Variables

| Variable | Description |
|---|---|
| `GITHUB_TOKEN` | GitHub Personal Access Token |
| `GEMINI_API_KEY` | Google Gemini API Key |
| `WKHTMLTOPDF_PATH` | Path to wkhtmltopdf binary |
