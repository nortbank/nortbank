# NortBank - Manual Saving System

A simple web application for manual deposit and withdrawal management using QRIS payments.

## Features

- User registration and login
- Manual deposit via QRIS (admin approval required)
- Manual withdrawal (admin approval required)
- Transaction history
- Admin panel for approving/rejecting requests
- SQLite database for data storage

## Local Development Setup

1. Clone or download the project files.

2. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

3. Place your QRIS QR code image at `static/img/qris.png`.

4. Run the application:
   ```
   python app.py
   ```

5. Open your browser to `http://localhost:5000`.

## Deployment

### Render (Recommended)

1. Create a new Web Service on Render.

2. Connect your GitHub repository.

3. Set the following:
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `gunicorn app:app`
   - **Environment**: Python 3

4. Deploy.

### Railway

1. Create a new project on Railway.

2. Connect your GitHub repository.

3. Railway should auto-detect Flask and use Gunicorn.

4. Deploy.

### PythonAnywhere

1. Create a new web app on PythonAnywhere.

2. Upload your files or clone from GitHub.

3. Set the WSGI configuration to point to `app:app`.

4. Install requirements via the console.

5. Reload the web app.

## Admin Access

- Username: `admin`
- Password: `admin123`

## Project Structure

- `app.py`: Main Flask application
- `requirements.txt`: Python dependencies
- `Procfile`: For Heroku-like deployments
- `instance/nortbank.db`: SQLite database (auto-created)
- `templates/`: HTML templates
- `static/`: CSS and images

## Security Note

This is a simple V1 implementation. In production, use proper password hashing, secure secrets, and additional validations.