# Third-party register

## Backend

The versions below are the direct dependencies declared in backend/requirements.txt.

- fastapi==0.168.0
- uvicorn[standard]==0.56.0
- SQLAlchemy==2.1.10
- psycopg[binary]==3.3.10
- pydantic-settings==2.16.4
- alembic==1.20.1
- PyYAML==6.0.4
- pymupdf==2.2
- pdfplumber==0.11.11
- openpyxl==3.1.5
- python-docx==1.2.0
- python-pptx==1.0.2
- pytest==9.2.0
- pytest-cov==6.3.0
- httpx2==2.18.1
- python-multipart==0.0.20

## Frontend

The direct dependencies declared in frontend/package.json are

- @vitejs/plugin-react ^5.0.0
- vite ^7.0.0
- react ^19.1.0
- react-dom ^19.1.0

## Runtime and data

- PostgreSQL 16 is used for the application database in Compose.
- LibreOffice Writer and Calc are installed in the backend image for document conversion.
- Tonbo RHP and exchange materials are local evaluation inputs. Expected Working and IC Note files are reference-only.
- The synthetic SME fixture is generated test data.
- Narrative generation uses a deterministic local path by default. Any optional external model deployment requires its own register entry before use.

Transitive package versions are recorded in the frontend lockfile and installed Python environment.
