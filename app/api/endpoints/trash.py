from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.orm import Session
from typing import List
from app.core.database import SessionLocal, engine, Base
from app.models.trash import TrashSchedule
from app.models.user import User
from app.models.calendar import Calendar
from app.schemas import trash as schemas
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
        # Use gemini-2.5-flash - fast, cost-effective, and available in 2026
        model = genai.GenerativeModel("gemini-2.5-flash")
        logger.info("Gemini model (gemini-2.5-flash) initialized successfully")

        # Save uploaded file temporarily to pass to the model if needed,
        # or pass bytes if supported. Gemini client handles bytes mostly via Part objects or specific methods.
        # Let's read file content
        content = await file.read()

        # Prepare prompt
        prompt = """
        このカレンダー画像を解析して、ゴミ収集スケジュールを抽出してください。
        以下のJSON形式でデータのみを出力してください。Markdownコードブロックは不要です。
        
        [
            {"month": MM, "day": DD, "weekday": "月" | "火" | "水" | "木" | "金" | "土" | "日", "trash_type": "カレンダーに書かれているゴミの種類"}
        ]
        
        - month: 月(1-12の数値)
        - day: 日(1-31の数値)
        - weekday: 曜日(漢字1文字)
        - trash_typeにはカレンダーに書かれているゴミの種類をそのまま正確に記載してください
          例: "可燃ごみ"、"プラスチック製容器包装"、"ペットボトル"、"びん・缶"、"粗大ごみ"、"資源ごみ" など
        - 同じ意味の表記は統一してください（例: "可燃ゴミ"と"可燃ごみ"→"可燃ごみ"に統一）
        - カレンダーに複数のゴミの種類が同じ日に記載されている場合は、それぞれ別の要素として出力してください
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

            # Log the raw response from Gemini API
            logger.info("Gemini API Response (raw):")
            logger.info(response.text)

            # Simple cleanup for JSON parsing if model returns markdown
            text = response.text.replace("```json", "").replace("```", "").strip()
            raw_data = json.loads(text)

            # Log the parsed data
            logger.info(
                f"Parsed raw data from Gemini: {json.dumps(raw_data, ensure_ascii=False, indent=2)}"
            )

            # 曜日マッピング
            weekday_map = {
                "月": 0,
                "火": 1,
                "水": 2,
                "木": 3,
                "金": 4,
                "土": 5,
                "日": 6,
            }

            # 年度候補を検証(現在年の-2年から+2年の範囲)
            current_year = datetime.now().year
            candidate_years = []

            if raw_data:
                first_entry = raw_data[0]
                month = first_entry["month"]
                day = first_entry["day"]
                weekday_str = first_entry["weekday"]
                expected_weekday = weekday_map.get(weekday_str)

                if expected_weekday is not None:
                    # 複数の候補年度で曜日をチェック
                    for candidate_year in range(current_year - 2, current_year + 3):
                        try:
                            test_date = datetime(candidate_year, month, day)
                            if test_date.weekday() == expected_weekday:
                                candidate_years.append(candidate_year)
                        except ValueError:
                            continue

                    logger.info(
                        f"Year candidates based on {month}/{day}={weekday_str}: {candidate_years}"
                    )

            # 候補が複数ある場合はユーザーに選択させる
            if len(candidate_years) > 1:
                logger.info("Multiple year candidates found, requiring user selection")
                return {
                    "status": "year_selection_required",
                    "message": "年度を特定できませんでした。カレンダーの開始年度を選択してください。",
                    "candidate_years": candidate_years,
                    "raw_data": raw_data,
                    "calendar_id": calendar_id,
                }

            # 候補が0の場合はエラー
            if len(candidate_years) == 0:
                logger.warning(
                    f"Could not determine year from weekday. Using current year {current_year}"
                )
                base_year = current_year
            else:
                # 候補が1つの場合は自動確定
                base_year = candidate_years[0]
                logger.info(
                    f"Year automatically determined: {base_year} (verified with {month}/{day} = {weekday_str})"
                )

            # データを変換(年度を付与)
            extracted_data = []
            for item in raw_data:
                month = item["month"]
                day = item["day"]

                # 年度の境界を考慮(4月スタートのカレンダーの場合)
                if month >= 4:
                    year = base_year
                else:
                    year = base_year + 1

                collection_date = f"{year}-{month:02d}-{day:02d}"
                extracted_data.append(
                    {"date": collection_date, "trash_type": item["trash_type"]}
                )

            logger.info(
                f"Converted data with year {base_year}: {json.dumps(extracted_data[:5], ensure_ascii=False)}... (showing first 5)"
            )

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

            # Log the full traceback to the log file
            logger.error(error_msg)
            logger.error(traceback.format_exc())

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


@router.post("/upload/confirm", response_model=List[schemas.TrashSchedule])
async def confirm_upload_with_year(
    data: dict,
    db: Session = Depends(get_db),
):
    """ユーザーが年度を選択した後、データを保存"""
    import logging
    import json

    logger = logging.getLogger(__name__)

    base_year = data["base_year"]
    raw_data = data["raw_data"]
    calendar_id = data.get("calendar_id")

    logger.info(f"Confirming upload with user-selected year: {base_year}")

    # データを変換(年度を付与)
    extracted_data = []
    for item in raw_data:
        month = item["month"]
        day = item["day"]

        # 年度の境界を考慮(4月スタートのカレンダーの場合)
        if month >= 4:
            year = base_year
        else:
            year = base_year + 1

        collection_date = f"{year}-{month:02d}-{day:02d}"
        extracted_data.append(
            {"date": collection_date, "trash_type": item["trash_type"]}
        )

    logger.info(
        f"Converted data with user-selected year {base_year}: {json.dumps(extracted_data[:5], ensure_ascii=False)}... (showing first 5)"
    )

    # Get or create calendar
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

    # Save schedules to database
    saved_schedules = []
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
            logger.error(f"Skipping invalid item: {item} - {e}")
            continue

    db.commit()
    logger.info(f"Successfully saved {len(saved_schedules)} schedules")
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
