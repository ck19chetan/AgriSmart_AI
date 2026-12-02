# AgriSmart AI – Software-only Smart Agriculture Mini Project

A beginner-friendly Flask + SQLite college project. It includes farmer, agriculture expert and admin dashboards; simulated IoT readings; farm profile; crop lifecycle checklist; expense/profit calculator; labour wage calculator; basic bilingual UI labels; browser voice support; CSV export; and a clearly labelled disease-upload demo.

## Important truth about the AI feature
No trained crop-disease model weights are bundled. Uploading a leaf image stores it and explains that a model is missing; it does **not** invent a disease or confidence score. To enable real predictions, obtain a properly licensed, validated model compatible with your target crops, install its weights in `ai_models/`, and implement/test its preprocessing and class mapping before presenting it as AI diagnosis.

## Run on Windows 10/11
1. Install Python 3.11 or 3.12 from https://www.python.org/downloads/ and tick **Add Python to PATH**.
2. Extract `AgriSmart_AI.zip`.
3. Open the extracted `AgriSmart_AI` folder in VS Code.
4. Double-click `run.bat`, or open the VS Code terminal and run:
   ```powershell
   py -3.11 -m venv .venv
   .venv\Scripts\activate
   python -m pip install -r requirements.txt
   python app.py
   ```
5. Open http://127.0.0.1:5000

The SQLite database is created automatically at `database/agrismart.db`.

## Demo accounts
- Admin: `admin@agrismart.local` / `ChangeMe123!`
- Expert: `expert@agrismart.local` / `Expert123!`
- Farmer: create an account using **Register**.

Change the demo passwords before sharing/deploying. For deployment, set `ADMIN_EMAIL`, `ADMIN_PASSWORD` and a long random `SECRET_KEY` as environment variables before the first database initialization. The starter stores SQLite in the app filesystem; Render's free ephemeral filesystem may reset on redeploy/restart. For persistent production data, attach a persistent disk or migrate to managed PostgreSQL.

## Push to GitHub
1. Create a new empty repository on GitHub.
2. Extract this ZIP.
3. In the project folder, open terminal:
   ```powershell
   git init
   git add .
   git commit -m "Initial AgriSmart AI project"
   git branch -M main
   git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
   git push -u origin main
   ```
4. Do not commit `.env`, passwords, private API keys, `.venv`, or the SQLite database if it contains real personal data. Add a `.gitignore` before pushing.

## Deploy on Render
1. Push the project to GitHub.
2. Sign in at https://render.com and choose **New + → Web Service**.
3. Connect the GitHub repository.
4. Use:
   - Runtime: Python
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn app:app`
5. Add environment variables `SECRET_KEY`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD`.
6. Deploy. Open the Render URL and test `/health`, registration, login and dashboards.

`render.yaml` is included as a deployment blueprint. SQLite on ephemeral hosting is suitable only for a short demonstration; use persistent storage or PostgreSQL for reliable long-term data.

## Features and limitations
- Sensor readings are random **simulated values**, not physical sensor readings.
- Weather is currently a demo placeholder; no live weather API is connected.
- The assistant gives basic rule-based general guidance, not a medical/agronomic diagnosis.
- Kannada/English selector is included; this starter translates core navigation labels. Expand the translation dictionary for every crop-specific content item before production.
- Voice uses browser Web Speech APIs. Speech recognition support varies by browser; Chrome/Edge generally offer the best support. Microphone access requires permission and usually HTTPS or localhost.
- Crop calendar steps are general planning prompts. Verify crop variety, district and season recommendations with University of Agricultural Sciences/KVK/local agriculture officers.
- Financial and yield outputs are estimates entered by the farmer, not guaranteed returns.

## Security notes
Change default credentials, set a strong secret key, use HTTPS, validate uploads and add CSRF protection/rate limiting before public production use. The included starter is an educational prototype, not a production-ready agricultural advisory service.


## Smart Sowing Advisor (starter demo)
The Soil & IoT Monitor page includes a crop selector for Rice, Tomato, Potato, Chilli, Maize, Cotton, Groundnut, Sugarcane, Wheat and Onion. It compares displayed simulated soil temperature and pH against illustrative starter screening bands and explains missing checks.

**This is not a validated sowing recommendation engine.** Sensor values are random simulations, moisture readings are not calibrated, and the example crop bands are not official district/variety recommendations. The tool must not approve real sowing. Before real-world use, replace the demo profiles with verified crop/variety/season guidance from the relevant state agricultural university, ICAR/KVK or agriculture department, and use calibrated sensors, soil tests and local weather data.
