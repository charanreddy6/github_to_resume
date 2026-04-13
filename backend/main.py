from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
import requests
import time
import json
import re
import tempfile
import os
from google import genai
import pdfkit
from dotenv import load_dotenv

load_dotenv()

WKHTMLTOPDF_PATH = os.getenv("WKHTMLTOPDF_PATH", r"C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe")
PDFKIT_CONFIG = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GITHUB_TOKEN or not GEMINI_API_KEY:
    raise RuntimeError("GITHUB_TOKEN and GEMINI_API_KEY must be set in environment variables or .env file")

gemini_client = genai.Client(api_key=GEMINI_API_KEY)

GITHUB_HEADERS = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json"
}

PDFKIT_OPTIONS = {
    "page-size": "A4",
    "margin-top": "20mm",
    "margin-bottom": "20mm",
    "margin-left": "22mm",
    "margin-right": "22mm",
    "encoding": "UTF-8",
    "no-outline": None,
}


class ResumeRequest(BaseModel):
    github_id: str


def fetch_user_profile(username: str):
    res = requests.get(f"https://api.github.com/users/{username}", headers=GITHUB_HEADERS)
    if res.status_code == 404:
        raise HTTPException(status_code=404, detail="GitHub user not found")
    res.raise_for_status()
    return res.json()


def fetch_repositories(username: str):
    repos = []
    page = 1
    while True:
        res = requests.get(
            f"https://api.github.com/users/{username}/repos",
            headers=GITHUB_HEADERS,
            params={"per_page": 30, "page": page, "sort": "updated"}
        )
        res.raise_for_status()
        data = res.json()
        if not data:
            break
        repos.extend(data)
        if len(data) < 30:
            break
        page += 1
    return repos[:20]


def fetch_readme(username: str, repo_name: str):
    res = requests.get(
        f"https://api.github.com/repos/{username}/{repo_name}/readme",
        headers={**GITHUB_HEADERS, "Accept": "application/vnd.github.v3.raw"}
    )
    if res.status_code == 200:
        return res.text[:2000]
    return ""


def get_summaries(repos: list, readmes: dict) -> dict:
    repo_blocks = []
    for i, repo in enumerate(repos):
        readme = readmes.get(repo["name"], "")
        repo_blocks.append(
            f"REPO_{i+1}:\n"
            f"Name: {repo.get('name')}\n"
            f"Description: {repo.get('description') or 'No description'}\n"
            f"Language: {repo.get('language') or 'Unknown'}\n"
            f"README excerpt: {readme[:1000] if readme else 'Not available'}"
        )

    prompt = (
        "For each of the following GitHub repositories, write a detailed and clear summary of 3 to 4 sentences. "
        "Cover: what the project does, its purpose or use case, the technologies and programming languages used, "
        "and any notable features or goals. Write in a professional tone that someone reading a resume can easily understand. "
        "Respond ONLY as a JSON array in this exact format, one object per repo, in the same order:\n"
        '[{"name": "<repo name>", "summary": "<summary text>"}, ...]\n\n'
        + "\n\n".join(repo_blocks)
    )

    models_to_try = ["models/gemini-2.5-flash", "models/gemini-2.5-flash-lite", "models/gemini-flash-latest"]
    raw = None
    for model in models_to_try:
        for attempt in range(3):
            try:
                response = gemini_client.models.generate_content(model=model, contents=prompt)
                raw = response.text.strip()
                break
            except Exception as e:
                if "503" in str(e) or "UNAVAILABLE" in str(e):
                    time.sleep(2 ** attempt)
                    continue
                break
        if raw:
            break

    summaries = {}
    if raw:
        try:
            clean = re.sub(r"^```[a-z]*\n?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
            items = json.loads(clean)
            for item in items:
                summaries[item["name"]] = item["summary"]
        except Exception:
            pass

    for repo in repos:
        if repo["name"] not in summaries:
            desc = repo.get("description") or ""
            lang = repo.get("language") or "unknown language"
            summaries[repo["name"]] = f"{repo['name']} is a {lang} project. {desc}".strip()

    return summaries


def build_html(profile: dict, repo_summaries: list) -> str:
    name     = profile.get("name") or profile.get("login", "")
    bio      = profile.get("bio") or ""
    email    = profile.get("email") or ""
    location = profile.get("location") or ""
    company  = (profile.get("company") or "").strip().lstrip("@")

    # Contact line under name in header
    contact_parts = []
    if email:
        contact_parts.append(email)
    if location:
        contact_parts.append(location)
    contact_line = " &nbsp;|&nbsp; ".join(contact_parts)

    # About Me section
    about_html = ""
    if bio:
        about_html = f"""
        <div class="section">
          <div class="section-bar">ABOUT ME</div>
          <p class="section-body">{bio}</p>
        </div>
        """

    # Currently Working At section
    company_html = ""
    if company:
        company_html = f"""
        <div class="section">
          <div class="section-bar">CURRENTLY WORKING AT</div>
          <p class="section-body company-name">{company}</p>
        </div>
        """

    # Skills — unique languages in two-column bullet list
    seen, skills = set(), []
    for item in repo_summaries:
        lang = item["language"]
        if lang and lang != "N/A" and lang not in seen:
            seen.add(lang)
            skills.append(lang)

    skills_html = ""
    if skills:
        mid = (len(skills) + 1) // 2
        col1 = "".join(f"<li>{s}</li>" for s in skills[:mid])
        col2 = "".join(f"<li>{s}</li>" for s in skills[mid:])
        skills_html = f"""
        <div class="section">
          <div class="section-bar">SKILLS</div>
          <div class="skills-columns">
            <ul class="skills-col">{col1}</ul>
            <ul class="skills-col">{col2}</ul>
          </div>
        </div>
        """

    # Projects
    projects_items = ""
    for item in repo_summaries:
        lang = item["language"] if item["language"] != "N/A" else ""
        stars = item["stars"]
        meta_parts = []
        if lang:
            meta_parts.append(lang)
        meta_parts.append(f"&#9733; {stars}")
        meta_line = " &nbsp;|&nbsp; ".join(meta_parts)
        projects_items += f"""
        <div class="project">
            <p class="project-name">{item['name']}</p>
            <p class="project-meta">{meta_line}</p>
            <p class="project-summary">{item['summary']}</p>
        </div>
        """

    projects_html = f"""
    <div class="section">
      <div class="section-bar">PROJECTS</div>
      {projects_items}
    </div>
    """

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{
    font-family: Arial, sans-serif;
    font-size: 11pt;
    color: #111;
    background: #fff;
  }}

  /* ── Header ── */
  .header {{
    text-align: center;
    margin-bottom: 18px;
  }}
  .name {{
    font-size: 26pt;
    font-weight: bold;
    letter-spacing: 1px;
    color: #111;
    line-height: 1.1;
    text-transform: uppercase;
  }}
  .contact-line {{
    font-size: 9.5pt;
    color: #444;
    margin-top: 5px;
  }}

  /* ── Sections ── */
  .section {{
    margin-bottom: 14px;
  }}
  .section-bar {{
    background: #c8cdd6;
    color: #1a2340;
    font-size: 9pt;
    font-weight: bold;
    letter-spacing: 1px;
    padding: 4px 8px;
    margin-bottom: 10px;
  }}
  .section-body {{
    font-size: 10.5pt;
    color: #333;
    line-height: 1.6;
    padding: 0 4px;
  }}
  .company-name {{
    font-weight: bold;
    font-size: 11pt;
    color: #111;
  }}

  /* ── Skills ── */
  .skills-columns {{
    display: flex;
    gap: 40px;
    padding: 0 4px;
  }}
  .skills-col {{
    list-style: disc;
    padding-left: 18px;
    flex: 1;
  }}
  .skills-col li {{
    font-size: 10.5pt;
    color: #111;
    margin-bottom: 4px;
    line-height: 1.5;
  }}

  /* ── Projects ── */
  .project {{
    margin-bottom: 14px;
    padding: 0 4px;
  }}
  .project-name {{
    font-size: 11pt;
    font-weight: bold;
    color: #111;
    margin-bottom: 2px;
  }}
  .project-meta {{
    font-size: 9.5pt;
    color: #666;
    margin-bottom: 4px;
  }}
  .project-summary {{
    font-size: 10.5pt;
    color: #444;
    line-height: 1.6;
  }}
</style>
</head>
<body>

  <!-- Header -->
  <div class="header">
    <p class="name">{name}</p>
    {'<p class="contact-line">' + contact_line + '</p>' if contact_line else ''}
  </div>

  {about_html}
  {company_html}
  {skills_html}
  {projects_html}

</body>
</html>"""


@app.post("/generate-resume")
async def generate_resume(req: ResumeRequest):
    username = req.github_id.strip()

    profile  = fetch_user_profile(username)
    all_repos = fetch_repositories(username)
    repos    = [r for r in all_repos if not r.get("fork")]

    readmes = {repo["name"]: fetch_readme(username, repo["name"]) for repo in repos}
    summaries = get_summaries(repos, readmes)

    repo_summaries = [
        {
            "name": repo["name"],
            "language": repo.get("language") or "N/A",
            "stars": repo.get("stargazers_count", 0),
            "summary": summaries.get(repo["name"], "")
        }
        for repo in repos
    ]

    html = build_html(profile, repo_summaries)

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    tmp.close()

    pdfkit.from_string(html, tmp.name, options=PDFKIT_OPTIONS, configuration=PDFKIT_CONFIG)

    return FileResponse(
        tmp.name,
        media_type="application/pdf",
        filename=f"{username}_resume.pdf",
        headers={"Content-Disposition": f"attachment; filename={username}_resume.pdf"}
    )
