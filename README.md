\# Jyotish V2



An open-source Vedic astrology application built with Python, FastAPI, Swiss Ephemeris and Ollama.



\## Features



\- Vedic birth chart calculations

\- Planetary positions and nakshatras

\- Dasha calculations

\- Navamsa (D9) and Dashamsa (D10)

\- Transit calculations

\- Twelve-month transit snapshots

\- AI-assisted astrology conversations using Ollama

\- English, Tamil and Tanglish responses

\- Optional compatibility chart comparison



\## Technology



\- Python

\- FastAPI

\- Swiss Ephemeris through pysweph

\- TimezoneFinder

\- Ollama

\- HTML, CSS and JavaScript



\## Local installation



1\. Install Python 3.12 or later.

2\. Install Ollama.

3\. Pull a supported chat model:



```bash

ollama pull llama3.2:3b

```



4\. Clone this repository:



```bash

git clone https://github.com/shriyasughirtha-ui/Jyotish.git

cd Jyotish

```



5\. Create and activate a virtual environment:



```bash

python -m venv .venv

```



Windows:



```cmd

.venv\\Scripts\\activate

```



6\. Install dependencies:



```bash

pip install -r requirements.txt

```



7\. Configure Ollama:



```cmd

set OLLAMA\_URL=http://127.0.0.1:11434

set OLLAMA\_MODEL=llama3.2:3b

```



8\. Start the application from the V2 directory:



```cmd

cd jyotish\_v2

uvicorn main:app --host 127.0.0.1 --port 8010

```



9\. Open `http://127.0.0.1:8010`.



\## AI configuration



Jyotish uses Ollama for AI-generated interpretations. The Ollama service must be running and accessible to the backend.



\## Licensing



This project is intended to be distributed under the GNU Affero General Public License version 3 (AGPL-3.0).



See the `LICENSE` file.



Third-party components, including Swiss Ephemeris distributed through pysweph, have their own copyright and licensing conditions. See `THIRD\_PARTY\_NOTICES.md`.



\## Disclaimer



Astrology is not scientifically validated. Interpretations are possibilities and should not replace professional medical, legal or financial advice.



\## Project status



Development and cloud deployment preparation are in progress.

