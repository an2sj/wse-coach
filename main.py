import csv
import io
import os
import sqlite3
from datetime import datetime
from typing import List

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from google import genai
from google.genai import types
from pydantic import BaseModel

app = FastAPI(title="WSE Smart Coach")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_PATH = "wse_mistakes.db"


def init_db():
  with sqlite3.connect(DB_PATH) as conn:
    conn.execute("""
            CREATE TABLE IF NOT EXISTS study_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT,
                unit_label TEXT,
                skill_type TEXT,
                question_text TEXT,
                correct_answer TEXT,
                explanation_ar TEXT,
                is_mistake INTEGER DEFAULT 0
            )
        """)


init_db()


class LessonAnalysis(BaseModel):
  extracted_question: str
  skill_category: str
  hint_ar: str
  correct_option: str
  why_correct_ar: str
  why_others_wrong_ar: List[str]
  practice_example_en: str


SYSTEM_PROMPT = """
You are an expert English tutor helping a student study Wall Street English lessons.
Analyze the uploaded screenshot of an exercise carefully.
1. Extract the exact question and choices visible in the image.
2. Identify the exact language skill or grammar rule tested (e.g., Present Perfect vs Past Simple, Collocations, Conditionals).
3. Provide a short guiding hint in Arabic WITHOUT revealing the answer directly.
4. State the correct answer clearly.
5. Explain in concise, clear Arabic why the correct option works and briefly why each other option is incorrect.
6. Provide one fresh practice sentence in English testing the exact same rule.
Keep the tone encouraging, crisp, and educational.
"""


@app.get("/")
def serve_ui():
  return FileResponse("index.html")


@app.post("/api/analyze")
async def analyze_screenshot(
    image: UploadFile = File(...),
    unit_label: str = Form("General"),
    save_as_mistake: bool = Form(False),
):
  api_key = os.getenv("GEMINI_API_KEY")
  if not api_key:
    raise HTTPException(
        status_code=500, detail="متغير GEMINI_API_KEY غير مضبوط في البيئة."
    )

  img_bytes = await image.read()
  mime_type = image.content_type or "image/png"

  try:
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[
            types.Part.from_bytes(data=img_bytes, mime_type=mime_type),
            "Analyze this Wall Street English exercise screenshot.",
        ],
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=LessonAnalysis,
            temperature=0.2,
        ),
    )
    result = LessonAnalysis.model_validate_json(response.text)

    with sqlite3.connect(DB_PATH) as conn:
      conn.execute(
          """
                INSERT INTO study_logs
                (created_at, unit_label, skill_type, question_text, correct_answer, explanation_ar, is_mistake)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
          (
              datetime.now().strftime("%Y-%m-%d %H:%M"),
              unit_label.strip() or "General",
              result.skill_category,
              result.extracted_question,
              result.correct_option,
              result.why_correct_ar,
              1 if save_as_mistake else 0,
          ),
      )

    return result.model_dump()

  except Exception as e:
    raise HTTPException(status_code=500, detail=f"خطأ أثناء التحليل: {str(e)}")


@app.get("/api/logs")
def get_logs(mistakes_only: bool = False):
  with sqlite3.connect(DB_PATH) as conn:
    conn.row_factory = sqlite3.Row
    query = "SELECT * FROM study_logs"
    if mistakes_only:
      query += " WHERE is_mistake = 1"
    query += " ORDER BY id DESC LIMIT 50"
    rows = conn.execute(query).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/logs/{log_id}/toggle-mistake")
def toggle_mistake(log_id: int):
  with sqlite3.connect(DB_PATH) as conn:
    conn.execute(
        "UPDATE study_logs SET is_mistake = 1 - is_mistake WHERE id = ?",
        (log_id,),
    )
  return {"status": "ok"}


@app.get("/api/export")
def export_csv():
  with sqlite3.connect(DB_PATH) as conn:
    rows = conn.execute("SELECT * FROM study_logs ORDER BY id DESC").fetchall()

  output = io.StringIO()
  output.write("\ufeff")
  writer = csv.writer(output)
  writer.writerow([
      "ID",
      "التاريخ",
      "الوحدة",
      "المهارة",
      "السؤال",
      "الإجابة الصحيحة",
      "الشرح",
      "خطأ للمراجعة",
  ])
  for r in rows:
    writer.writerow(r)

  output.seek(0)
  return StreamingResponse(
      iter([output.getvalue()]),
      media_type="text/csv",
      headers={"Content-Disposition": "attachment; filename=wse_study_log.csv"},
  )
