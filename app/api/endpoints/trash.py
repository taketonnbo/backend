from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.orm import Session
from typing import List
from backend.app.core.database import SessionLocal, engine, Base
from backend.app.models.trash import TrashSchedule
from backend.app.models.user import User
from backend.app.models.calendar import Calendar
from backend.app.schemas import trash as schemas
from datetime import datetime, timedelta

Base.metadata.create_all(bind=engine)

router = APIRouter()


# Dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/upload", response_model=List[schemas.TrashSchedule])
async def upload_calendar(
    file: UploadFile = File(...),
    calendar_id: int | None = None,
    db: Session = Depends(get_db),
):
    # Placeholder for AI processing
    # In a real scenario, we would save the file, send it to GPT-4o/Gemini,
    # parse the response, and save to DB.

    # Process with Gemini if API key is present
    import os
    import google.generativeai as genai
    import json

    saved_schedules = []
    api_key = os.getenv("GOOGLE_API_KEY")  # User will set this

    if api_key:
        import logging

        logger = logging.getLogger(__name__)
        logger.info(f"API Key configured: {api_key[:10]}...")
        genai.configure(api_key=api_key)
        # Use gemini-3-flash - fast, cost-effective, and available in 2026
        model = genai.GenerativeModel("gemini-3-flash")
        logger.info("Gemini model (gemini-3-flash) initialized successfully")

        # Save uploaded file temporarily to pass to the model if needed,
        # or pass bytes if supported. Gemini client handles bytes mostly via Part objects or specific methods.
        # Let's read file content
        content = await file.read()

        # Prepare prompt
        prompt = """
        このカレンダー画像を解析して、ゴミ収集スケジュールを抽出してください。
        以下のJSON形式でデータのみを出力してください。Markdownコードブロックは不要です。
        
        [
            {"date": "YYYY-MM-DD", "trash_type": "可燃ごみ" | "資源ごみ" | "不燃ごみ" | "その他"}
        ]
        
        日付は現在の年(または画像内の年)を使用し、正確な日付(YYYY-MM-DD)に変換してください。
        trash_typeは画像の色やテキストから判断し、"可燃ごみ", "資源ごみ", "不燃ごみ", "その他" のいずれかに分類してください。
        """

        try:
            # Determine mime_type explicitly to handle HEIC/HEIF correctly
            mime_type = file.content_type
            if file.filename:
                ext = file.filename.lower().split(".")[-1]
                if ext in ["heic", "heif"]:
                    mime_type = "image/heic"
                elif ext in ["jpg", "jpeg"]:
                    mime_type = "image/jpeg"
                elif ext == "png":
                    mime_type = "image/png"
                elif ext == "webp":
                    mime_type = "image/webp"

            # Fallback to detected content_type if determined is empty (though manual check covers common ones)
            if not mime_type:
                mime_type = file.content_type

            response = model.generate_content(
                [{"mime_type": mime_type, "data": content}, prompt]
            )

            # Simple cleanup for JSON parsing if model returns markdown
            text = response.text.replace("```json", "").replace("```", "").strip()
            extracted_data = json.loads(text)

            # Get or create calendar (reusing existing logic)
            if calendar_id:
                calendar = db.query(Calendar).filter(Calendar.id == calendar_id).first()
                if not calendar:
                    raise HTTPException(status_code=404, detail="Calendar not found")
            else:
                user = db.query(User).filter(User.username == "default_user").first()
                if not user:
                    user = User(username="default_user", email="default@example.com")
                    db.add(user)
                    db.commit()
                    db.refresh(user)

                calendar = (
                    db.query(Calendar)
                    .filter(Calendar.user_id == user.id, Calendar.name == "My Calendar")
                    .first()
                )
                if not calendar:
                    calendar = Calendar(name="My Calendar", user_id=user.id)
                    db.add(calendar)
                    db.commit()
                    db.refresh(calendar)

            # Define TRASH_TYPES to match frontend expected values if needed,
            # though the prompt instructs specific values.

            for item in extracted_data:
                try:
                    c_date = datetime.strptime(item["date"], "%Y-%m-%d").date()
                    t_type = item["trash_type"]

                    # Deduplicate
                    exists = (
                        db.query(TrashSchedule)
                        .filter(
                            TrashSchedule.collection_date == c_date,
                            TrashSchedule.trash_type == t_type,
                            TrashSchedule.calendar_id == calendar.id,
                        )
                        .first()
                    )

                    if not exists:
                        db_item = TrashSchedule(
                            trash_type=t_type,
                            collection_date=c_date,
                            calendar_id=calendar.id,
                        )
                        db.add(db_item)
                        saved_schedules.append(db_item)
                except ValueError as e:
                    print(f"Skipping invalid item: {item} - {e}")
                    continue

            db.commit()
            return db.query(TrashSchedule).all()

        except Exception as e:
            error_msg = f"AI processing failed: {str(e)}"
            import traceback

            traceback.print_exc()
            # Instead of silently failing, raise an HTTP error so the user knows what happened
            raise HTTPException(status_code=500, detail=error_msg)

    # --- MOCK DATA GENERATION (Fallback) ---
    # Only run if AI didn't return or API key is missing
    if not api_key:
        # Mock data generation for 12 months
        current_date = datetime.now()
        # ... (rest of the mock logic)

        # Get or create calendar
        if calendar_id:
            calendar = db.query(Calendar).filter(Calendar.id == calendar_id).first()
            if not calendar:
                raise HTTPException(status_code=404, detail="Calendar not found")
        else:
            # Get or create default user
            user = db.query(User).filter(User.username == "default_user").first()
            if not user:
                user = User(username="default_user", email="default@example.com")
                db.add(user)
                db.commit()
                db.refresh(user)

            # Get or create default calendar
            calendar = (
                db.query(Calendar)
                .filter(Calendar.user_id == user.id, Calendar.name == "My Calendar")
                .first()
            )
            if not calendar:
                calendar = Calendar(name="My Calendar", user_id=user.id)
                db.add(calendar)
                db.commit()
                db.refresh(calendar)

        # Generate schedules for the next 12 months
        for i in range(365):
            target_date = current_date + timedelta(days=i)
            weekday = target_date.weekday()  # 0=Mon, 1=Tue, ..., 6=Sun
            day = target_date.day

            trash_type = None

            # Logic for mock schedule:
            # Burnable: Tuesday (1) and Friday (4)
            if weekday in [1, 4]:
                trash_type = "可燃ごみ"
            # Recyclable: Wednesday (2)
            elif weekday == 2:
                trash_type = "資源ごみ"
            # Non-burnable: 2nd Thursday (3) of the month
            elif weekday == 3 and 8 <= day <= 14:
                trash_type = "不燃ごみ"

            if trash_type:
                # Check if exists to prevent duplicates (simple check)
                exists = (
                    db.query(TrashSchedule)
                    .filter(
                        TrashSchedule.collection_date == target_date.date(),
                        TrashSchedule.trash_type == trash_type,
                        TrashSchedule.calendar_id == calendar.id,
                    )
                    .first()
                )

                if not exists:
                    db_item = TrashSchedule(
                        trash_type=trash_type,
                        collection_date=target_date.date(),
                        calendar_id=calendar.id,
                    )
                    db.add(db_item)
                    saved_schedules.append(db_item)

        db.commit()
        # Return all schedules in DB to show full calendar
        return db.query(TrashSchedule).all()

    # If API key existed but failed, we might want to return what we have or error.
    # For now, let's just return current DB state if AI failed but didn't crash request
    return db.query(TrashSchedule).all()


@router.get("/", response_model=List[schemas.TrashSchedule])
def read_schedules(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    schedules = db.query(TrashSchedule).offset(skip).limit(limit).all()
    return schedules


@router.put("/{schedule_id}", response_model=schemas.TrashSchedule)
def update_schedule(
    schedule_id: int,
    schedule: schemas.TrashScheduleCreate,
    db: Session = Depends(get_db),
):
    db_schedule = (
        db.query(TrashSchedule).filter(TrashSchedule.id == schedule_id).first()
    )
    if db_schedule is None:
        raise HTTPException(status_code=404, detail="Schedule not found")

    db_schedule.trash_type = schedule.trash_type  # type: ignore
    db_schedule.collection_date = schedule.collection_date  # type: ignore
    db.commit()
    db.refresh(db_schedule)
    return db_schedule


@router.delete("/{schedule_id}", response_model=schemas.TrashSchedule)
def delete_schedule(schedule_id: int, db: Session = Depends(get_db)):
    db_schedule = (
        db.query(TrashSchedule).filter(TrashSchedule.id == schedule_id).first()
    )
    if db_schedule is None:
        raise HTTPException(status_code=404, detail="Schedule not found")

    db.delete(db_schedule)
    db.commit()
    return db_schedule
