<div align="center">

  <img src="frontend/public/researchiq-logo.png" alt="ResearchIQ Logo" width="150"/>

  <h1>ResearchIQ</h1>
  <h3>Company Research and Strategic Account Planning</h3>

  <p>AI-Powered Business Intelligence and Company Research</p>

  <img src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white"/>
  <img src="https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB"/>
  <img src="https://img.shields.io/badge/Flask-000000?style=for-the-badge&logo=flask&logoColor=white"/>
  <img src="https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white"/>
  <img src="https://img.shields.io/badge/Tailwind_CSS-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white"/>
  <img src="https://img.shields.io/badge/JavaScript-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black"/>
  <img src="https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white"/>
  <img src="https://img.shields.io/badge/Google_Gemini-4285F4?style=for-the-badge&logo=googlegemini&logoColor=white"/>
  <img src="https://img.shields.io/badge/LangChain-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white"/>
  <img src="https://img.shields.io/badge/Serper_API-34A853?style=for-the-badge"/>
  <img src="https://img.shields.io/badge/SEC_EDGAR-003366?style=for-the-badge"/>

  <br/><br/>

  <a href="https://research-iq-teal.vercel.app/">
    <img src="https://img.shields.io/badge/Live_Demo-ResearchIQ-blue?style=for-the-badge&logo=vercel"/>
  </a>

</div>

---
# ResearchIQ
### Company Research and Strategic Account Planning

ResearchIQ is an AI-powered business intelligence and company research application that automates the collection, analysis, and visualization of publicly available company information. It combines web search, official financial records, and generative AI to support strategic account planning.

## Overview

Traditional company research requires collecting information from multiple sources, analysing financial reports, and identifying business opportunities manually.

ResearchIQ simplifies this process by providing a unified conversational interface and an interactive dashboard, with an emphasis on evidence-based information and factual accuracy.

## Key Features

- Natural language company search
- Company profile and executive information
- Annual revenue and employee statistics
- Historical revenue and net income analysis
- Segment-wise revenue visualization
- Go-to-market strategy recommendations
- Sales motion recommendations
- Competitor landscape
- Partner ecosystem
- Side-by-side company comparison
- Interactive financial charts
- Context-aware conversational assistant
- PDF report generation
- Source attribution and evidence validation
- Graceful handling of unavailable information

## Technology Stack

| Component | Technology |
|-----------|------------|
| Frontend | React.js, Vite |
| Styling | Tailwind CSS |
| Backend | Python, Flask |
| Database | SQLite |
| AI Model | Google Gemini |
| AI Integration | LangChain |
| Web Search | Serper API |
| Financial Data | SEC EDGAR, XBRL |
| Data Visualization | SVG |
| API Communication | REST API, JSON |
| Version Control | Git, GitHub |

## System Architecture

```mermaid
flowchart TD
    A[User] <--> B[React Frontend]
    B <-->|REST API| C[Flask Backend]
    C <--> D[Serper Search API]
    C <--> E[SEC EDGAR]
    C <--> F[Gemini AI and LangChain]
    C <--> G[(SQLite Database)]
```

## How It Works

1. The user enters a company name or natural language query.
2. The Flask backend processes the request.
3. Serper retrieves relevant publicly available company information.
4. SEC EDGAR provides available official financial records.
5. Retrieved information is processed and organized.
6. Gemini generates contextual analysis and strategic recommendations.
7. The results are displayed through an interactive research dashboard.
8. Users can compare companies or export research reports as PDFs.

## Installation and Setup

### Prerequisites

- Python 3.11 or above
- Node.js and npm
- Git
- Gemini API Key
- Serper API Key

### 1. Clone the Repository

```bash
git clone https://github.com/dhruvcgc07/Research-IQ.git
cd Research-IQ
```

### 2. Backend Setup

```powershell
cd backend

python -m venv .venv

.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

### 3. Environment Variables

Create a `.env` file inside the backend directory.

```env
GEMINI_API_KEY=your_gemini_api_key
SERPER_API_KEY=your_serper_api_key
SEC_USER_AGENT=YourName your_email@example.com
LLM_PROVIDER=auto
HOST=127.0.0.1
PORT=5000
FLASK_DEBUG=0
CORS_ORIGINS=http://localhost:5173
```

### 4. Start the Backend

```powershell
python app.py
```

Backend URL:

```
http://127.0.0.1:5000
```

### 5. Frontend Setup

Open a separate terminal in the project directory.

```bash
cd frontend
npm install
npm run dev
```

Frontend URL:

```
http://localhost:5173
```

## Example Queries

- Research Microsoft
- About Google
- Research Tesla
- Summarize Microsoft
- Find stakeholders
- Find go-to-market signals

## Data Accuracy and Reliability

ResearchIQ prioritizes official financial filings whenever available. Information retrieved from web searches is supported by source references where possible.

- Missing information is not intentionally fabricated.
- Official financial records are prioritized.
- Financial reporting periods are identified.
- AI-generated recommendations are distinguished from retrieved facts.
- Users are encouraged to independently verify important business information.

## Target Users

- Business analysts
- Market researchers
- Sales professionals
- Business development teams
- Strategic account managers
- Students and academic researchers

## Limitations

- Requires an active internet connection.
- Depends on external API availability and rate limits.
- Private company information may be limited.
- Financial coverage depends on available regulatory filings.
- Response time varies according to external services.
- AI-generated recommendations require human verification.

## Future Scope

- Expanded international financial data coverage
- Improved private company research
- Advanced competitive intelligence
- CRM integration
- Automated company monitoring
- Multi-user account management
- Improved research performance and scalability

## Disclaimer

ResearchIQ is developed for academic, educational, and preliminary business research purposes. AI-generated insights should not be considered professional financial or investment advice.

**ResearchIQ — From Company Information to Strategic Intelligence.**
