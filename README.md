# EquipEase – AI Equipment Booking and Reservation Assistant

A Streamlit chatbot that uses an OpenAI model with function calling and PostgreSQL to check equipment availability and create, retrieve, modify, and cancel reservations.

## Features

- Natural-language equipment booking assistant.
- OpenAI tool/function calling connected to real Python functions.
- PostgreSQL-backed equipment inventory and reservations.
- Availability checks for a requested date/time range.
- Multiple physical units per equipment type.
- PostgreSQL exclusion constraint to prevent overlapping bookings for the same physical unit.
- Retrieve, modify, and cancel reservations.
- Streamlit inventory, reservation and dashboard pages.

## Technology stack

Python, Streamlit, OpenAI API, PostgreSQL, psycopg2, Pandas.

## 1. Requirements

- Python 3.10+
- PostgreSQL database (Neon PostgreSQL is suitable)
- OpenAI API key
- Git

## 2. Clone and install

```bash
git clone https://github.com/YOUR_USERNAME/AI-Equipment-Booking-Assistant.git
cd AI-Equipment-Booking-Assistant
python -m venv venv
```

Windows:
```bash
venv\\Scripts\\activate
```

macOS/Linux:
```bash
source venv/bin/activate
```

Install dependencies:
```bash
pip install -r requirements.txt
```

## 3. Configure secrets

Create `.streamlit/secrets.toml`:

```toml
OPENAI_API_KEY = "your-openai-api-key"
DATABASE_URL = "your-postgresql-connection-string"
```

Do not commit this file or share your API key. The repository includes `.streamlit/secrets.toml.example` as a template.

## 4. Initialize the database

The application creates its tables and exclusion constraint automatically when it starts. To add the sample inventory, run `schema.sql` once in your PostgreSQL SQL editor. The sample inserts are safe to run more than once.

The database user must have permission to create the `btree_gist` extension. On managed PostgreSQL, check the provider's extension support/permissions. If the extension is already enabled, the app can use it.

## 5. Run

```bash
streamlit run app.py
```

Enter your name in the sidebar. Use the AI Assistant page to interact with the booking assistant.

## Example prompts

- Is a projector available tomorrow from 10 AM to 12 PM?
- Book a camera on 2026-12-15 from 2 PM to 4 PM.
- Show my reservations.
- Change booking BK1 to 2026-12-16 from 9 AM to 11 AM.
- Cancel booking BK1.

The assistant asks for confirmation before creating, modifying, or cancelling reservations.

## Database design

- `equipment`: equipment types and total physical quantity.
- `reservations`: user, equipment, physical unit, time range and status.

Each physical unit is assigned a unit number. The PostgreSQL GiST exclusion constraint prevents two confirmed reservations from overlapping on the same equipment unit. Reservations use half-open time ranges `[start, end)`, so a booking can begin exactly when the previous booking ends.

## Deployment

Deploy the GitHub repository using Streamlit Community Cloud:
1. Create a new app and select this repository.
2. Set the main file path to `app.py`.
3. Add `OPENAI_API_KEY` and `DATABASE_URL` in the app's Secrets settings.
4. Deploy.

Keep `.streamlit/secrets.toml` out of GitHub.

## Important limitations / production hardening

This recruitment-demo version uses a name entered in the sidebar rather than authenticated accounts. For production, implement authentication and use a stable user ID instead of trusting a typed name. Add rate limits, audit logging, input validation, and admin-only inventory management before real-world use.
