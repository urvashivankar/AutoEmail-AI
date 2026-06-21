@echo off
echo Starting Backend...
start cmd /k "cd backend && .\venv\Scripts\activate && pip install -r requirements.txt && uvicorn main:app --port 8002"

echo Starting Frontend...
start cmd /k "cd frontend && python -m http.server 8080"

echo.
echo Both services have been started in separate windows!
echo Frontend is available at: http://localhost:8080/
echo Backend is available at: http://localhost:8002/
echo.
pause
