# Smart Student Feedback Management System
Flask, SQLite, Bootstrap 5, Chart.js and Font Awesome. The browser needs internet access to load the last three.

## Run in VS Code
1. Install Python 3.10 or newer (tick "Add to PATH" on Windows) and the VS Code Python extension.
2. Unzip, then use File > Open Folder > SmartStudentFeedback.
3. Open Terminal > New Terminal.
4. Create a virtual environment: `python -m venv venv`
5. Activate it. Windows PowerShell: `venv\Scripts\Activate.ps1` (Command Prompt: `venv\Scripts\activate.bat`). macOS/Linux: `source venv/bin/activate`
6. Install: `pip install -r requirements.txt`
7. Run: `python app.py`, then open http://127.0.0.1:5000

`database.db` is created with sample data on first run. Delete it to reset.

## Logins (local development only)
| Role | Email | Password |
|---|---|---|
| Admin | admin@college.edu | Admin@123 |
| Student | kavin@college.edu | Student@123 |
| Student | divya@college.edu | Student@123 |

Sample teachers: Dr. Priya Raman, Mr. Arun Kumar.

## Notes
- Anonymous feedback hides the name in admin views and CSV. The database still links it to the student to block duplicates.
- Dates are stored in UTC.
- Before real deployment: change the default passwords, set `SECRET_KEY`, turn off `debug`, and use a production server.
