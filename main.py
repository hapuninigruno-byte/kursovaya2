import os
import io
from datetime import datetime, timedelta
from urllib.parse import quote
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, Header, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session, create_engine, select, SQLModel, and_

# Библиотеки для работы с Excel
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, Border, Side, PatternFill
from openpyxl.utils import get_column_letter
import calendar

from models import Group, Lesson, ScheduleChange, Holiday
from typing import List

ADMIN_PASS = "1234"
sqlite_url = "sqlite:///database.db"
engine = create_engine(sqlite_url, connect_args={"check_same_thread": False})

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Создание таблиц при старте
    SQLModel.metadata.create_all(engine)
    yield

app = FastAPI(title="Smart Schedule System", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_session():
    with Session(engine) as session:
        yield session

# --- ЭКСПОРТ В EXCEL (.XLSX) ---
@app.get("/export/excel/{group_id}")
def export_excel(group_id: int, start_date: str, period: str = "week", session: Session = Depends(get_session)):
    group = session.get(Group, group_id)
    g_name = group.name if group else "Группа"
    
    dt = datetime.strptime(start_date, "%Y-%m-%d")
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Расписание"

    # Стили
    thin_border = Border(left=Side(style='thin'), right=Side(style='thin'), top=Side(style='thin'), bottom=Side(style='thin'))
    header_fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
    holiday_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")

    if period == "month":
        # ЛОГИКА КАЛЕНДАРЯ
        ws.merge_cells('A1:G1')
        header_cell = ws['A1']
        months_ru = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
        header_cell.value = f"Расписание {g_name}: {months_ru[dt.month-1]} {dt.year}"
        header_cell.font = Font(bold=True, size=16)
        header_cell.alignment = Alignment(horizontal='center')

        days_ru = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
        for col, day in enumerate(days_ru, 1):
            cell = ws.cell(row=2, column=col)
            cell.value = day
            cell.font = Font(bold=True)
            cell.alignment = Alignment(horizontal='center')
            cell.fill = header_fill
            cell.border = thin_border
            ws.column_dimensions[get_column_letter(col)].width = 25

        # Получаем все уроки и праздники месяца
        first_day = dt.replace(day=1)
        last_day = dt.replace(day=calendar.monthrange(dt.year, dt.month)[1])
        
        lessons = session.exec(select(Lesson).where(and_(
            Lesson.group_id == group_id, 
            Lesson.lesson_date >= first_day.strftime("%Y-%m-%d"),
            Lesson.lesson_date <= last_day.strftime("%Y-%m-%d")
        ))).all()
        
        holidays = session.exec(select(Holiday).where(and_(
            Holiday.date >= first_day.strftime("%Y-%m-%d"),
            Holiday.date <= last_day.strftime("%Y-%m-%d")
        ))).all()
        h_dict = {h.date: h.name for h in holidays}

        # Отрисовка сетки
        cal = calendar.monthcalendar(dt.year, dt.month)
        curr_row = 3
        for week in cal:
            max_lessons_in_week = 0
            # Сначала определяем высоту строки (по макс количеству уроков в дне)
            for day_idx, day_num in enumerate(week):
                if day_num == 0: continue
                d_str = dt.replace(day=day_num).strftime("%Y-%m-%d")
                day_lessons = [l for l in lessons if l.lesson_date == d_str]
                max_lessons_in_week = max(max_lessons_in_week, len(day_lessons))

            # Рисуем неделю
            for day_idx, day_num in enumerate(week):
                cell = ws.cell(row=curr_row, column=day_idx+1)
                cell.border = thin_border
                cell.alignment = Alignment(vertical='top', wrap_text=True)
                
                if day_num == 0:
                    cell.fill = PatternFill(start_color="F9F9F9", end_color="F9F9F9", fill_type="solid")
                    continue

                d_str = dt.replace(day=day_num).strftime("%Y-%m-%d")
                content = [f"{day_num}\n"]
                
                if d_str in h_dict:
                    content.append(f" Праздник: {h_dict[d_str]}")
                    cell.fill = holiday_fill
                else:
                    day_lessons = sorted([l for l in lessons if l.lesson_date == d_str], key=lambda x: x.lesson_number)
                    for l in day_lessons:
                        content.append(f"{l.lesson_number}. {l.subject} ({l.room})")
                
                cell.value = "\n".join(content)
            
            # Увеличиваем высоту строки в зависимости от количества уроков (примерно 20 пунктов на строку текста + запас)
            # Считаем общее количество строк текста во всей неделе для этой строки Excel
            max_lines_in_week = 1
            for day_idx, day_num in enumerate(week):
                if day_num == 0: continue
                d_str = dt.replace(day=day_num).strftime("%Y-%m-%d")
                day_lessons = [l for l in lessons if l.lesson_date == d_str]
                # Примерный расчет строк: 1 (дата) + (кол-во уроков * среднее кол-во строк на урок)
                # Урок может занимать 1-2 строки из-за переноса
                lines = 1 + (len(day_lessons) * 2) 
                if d_str in h_dict: lines = 2
                max_lines_in_week = max(max_lines_in_week, lines)
            
            ws.row_dimensions[curr_row].height = max(85, max_lines_in_week * 16)
            curr_row += 1

    else:
        # ЛОГИКА НЕДЕЛИ (прежняя, но с улучшениями)
        ws.merge_cells('A1:F1')
        header_cell = ws['A1']
        header_cell.value = f"Расписание: {g_name} (Неделя с {start_date})"
        header_cell.font = Font(bold=True, size=14)
        header_cell.alignment = Alignment(horizontal='center')

        dates = [(dt + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(5)]
        lessons = session.exec(select(Lesson).where(and_(Lesson.group_id == group_id, Lesson.lesson_date.in_(dates)))).all()
        holidays = session.exec(select(Holiday).where(Holiday.date.in_(dates))).all()
        h_dict = {h.date: h.name for h in holidays}

        columns = ["Пара", "Понедельник", "Вторник", "Среда", "Четверг", "Пятница"]
        ws.append(columns)
        for cell in ws[2]:
            cell.font = Font(bold=True)
            cell.fill = header_fill
            cell.border = thin_border

        ws.column_dimensions['A'].width = 15
        for col in ['B', 'C', 'D', 'E', 'F']:
            ws.column_dimensions[col].width = 30

        times = ["08:00-09:20", "09:30-10:50", "11:00-12:20", "12:40-14:00", "14:10-15:30", "15:40-17:00", "17:10-18:30"]
        for n in range(1, 8):
            row_content = [f"{n} пара\n{times[n-1]}"]
            for d_str in dates:
                if d_str in h_dict:
                    row_content.append(f" Праздник: {h_dict[d_str]}")
                else:
                    l = next((x for x in lessons if x.lesson_number == n and x.lesson_date == d_str), None)
                    row_content.append(f"{l.subject}\nКаб: {l.room}\n{l.teacher}" if l else "")
            
            ws.append(row_content)
            for cell in ws[ws.max_row]:
                cell.border = thin_border
                cell.alignment = Alignment(wrap_text=True, vertical='center')
                if " " in str(cell.value): cell.fill = holiday_fill

    # Сохранение
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    filename = f"Schedule_{g_name}_{start_date}.xlsx"
    encoded_filename = quote(filename)
    headers = {'Content-Disposition': f"attachment; filename*=UTF-8''{encoded_filename}"}
    return StreamingResponse(output, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', headers=headers)

@app.get("/holidays")
def get_holidays(session: Session = Depends(get_session)):
    return session.exec(select(Holiday)).all()

@app.post("/holidays")
def create_holiday(holiday: Holiday, session: Session = Depends(get_session), x_password: str = Header(None)):
    if x_password != ADMIN_PASS: raise HTTPException(403)
    session.add(holiday); session.commit(); session.refresh(holiday); return holiday

@app.delete("/holidays/{id}")
def delete_holiday(id: int, session: Session = Depends(get_session), x_password: str = Header(None)):
    if x_password != ADMIN_PASS: raise HTTPException(403)
    item = session.get(Holiday, id)
    if item: session.delete(item); session.commit()
    return {"ok": True}

# --- ОСТАЛЬНЫЕ ЭНДПОИНТЫ API ---
@app.get("/groups")
def read_groups(session: Session = Depends(get_session)):
    return session.exec(select(Group)).all()

@app.post("/groups")
def create_group(group: Group, session: Session = Depends(get_session), x_password: str = Header(None)):
    if x_password != ADMIN_PASS: raise HTTPException(403)
    session.add(group); session.commit(); session.refresh(group); return group

@app.get("/schedule/{group_id}")
def read_schedule(group_id: int, start_date: str, session: Session = Depends(get_session)):
    dt = datetime.strptime(start_date, "%Y-%m-%d")
    dates = [(dt + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)]
    return session.exec(select(Lesson).where(and_(Lesson.group_id == group_id, Lesson.lesson_date.in_(dates)))).all()

@app.post("/lessons")
def create_lesson(lesson: Lesson, session: Session = Depends(get_session), x_password: str = Header(None)):
    if x_password != ADMIN_PASS: raise HTTPException(403)
    session.add(lesson)
    change = ScheduleChange(group_id=lesson.group_id, new_subject=f"Изм. {lesson.lesson_date}: {lesson.subject}")
    session.add(change); session.commit(); return {"ok": True}

@app.delete("/lessons/{id}")
def delete_lesson(id: int, session: Session = Depends(get_session), x_password: str = Header(None)):
    if x_password != ADMIN_PASS: raise HTTPException(403)
    item = session.get(Lesson, id)
    if item:
        change = ScheduleChange(group_id=item.group_id, new_subject=f"Удален урок {item.lesson_date}")
        session.add(change); session.delete(item); session.commit()
    return {"ok": True}

@app.get("/sync/{group_id}")
def sync_updates(group_id: int, last_sync: str, session: Session = Depends(get_session)):
    try:
        dt_sync = datetime.fromisoformat(last_sync.replace('Z', '+00:00'))
        changes = session.exec(select(ScheduleChange).where(and_(ScheduleChange.group_id == group_id, ScheduleChange.updated_at > dt_sync))).all()
        return {"changes": [c.new_subject for c in changes], "server_time": datetime.utcnow().isoformat()}
    except: return {"changes": [], "server_time": datetime.utcnow().isoformat()}

@app.get("/")
def read_index(): return FileResponse("index.html")

@app.get("/secret-admin")
def read_admin(): return FileResponse("admin.html")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
