@echo off
title ExamMate AI - School Exam Preparation Assistant
echo ========================================================
echo        Starting ExamMate AI - School Exam Assistant
echo ========================================================
echo.
echo 1. Starting Backend API & Unified Frontend on http://127.0.0.1:8000
echo.

cd /d "%~dp0"
call .\.venv\Scripts\activate.bat
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
pause
