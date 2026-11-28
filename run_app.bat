@echo off
title ExamMate AI - School Exam Preparation Assistant
echo ========================================================
echo        Starting ExamMate AI - School Exam Assistant
echo ========================================================
echo.
echo 1. Starting Backend API & Unified Frontend on http://127.0.0.1:8000
echo.

cd backend
call .\venv\Scripts\activate.bat
python run.py
pause
