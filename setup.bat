@echo off
setlocal
python -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
echo.
echo Setup complete.
echo 1. Edit .env with your SQL Server username and password.
echo 2. Run: python test_db.py
 echo 3. If connected, run: python app.py
pause
