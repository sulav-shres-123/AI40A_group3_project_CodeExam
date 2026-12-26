# Third-party notices and attributions

CodeExam uses the following third-party software and services. Each item is listed
with its project home and its licence. The full licence texts are in each project's own
repository.

## Python dependencies (`requirements.txt`)

| Package | Home page | Licence (as stated by upstream) |
|---------|-----------|---------------------------------|
| blinker | https://github.com/pallets-ecosystem/blinker | MIT |
| click | https://palletsprojects.com/p/click/ | BSD-3-Clause |
| Flask | https://palletsprojects.com/p/flask/ | BSD-3-Clause |
| Flask-WTF | https://github.com/lepture/flask-wtf | BSD-3-Clause |
| itsdangerous | https://palletsprojects.com/p/itsdangerous/ | BSD-3-Clause |
| Jinja2 | https://palletsprojects.com/p/jinja/ | BSD-3-Clause |
| MarkupSafe | https://palletsprojects.com/p/markupsafe/ | BSD-3-Clause |
| Pillow | https://python-pillow.org/ | MIT-CMU |
| PyMySQL | https://github.com/PyMySQL/PyMySQL | MIT |
| python-dotenv | https://github.com/theskumar/python-dotenv | BSD-3-Clause |
| requests | https://requests.readthedocs.io/ | Apache-2.0 |
| waitress | https://github.com/Pylons/waitress | ZPL-2.1 |
| Werkzeug | https://palletsprojects.com/p/werkzeug/ | BSD-3-Clause |
| WTForms | https://wtforms.readthedocs.io/ | BSD-3-Clause |
| cryptography | https://cryptography.io/ | Apache-2.0 / BSD-3-Clause (dual) |

Licences were checked against the installed packages on 26 December 2026.

## Frontend assets

| Asset | Home page | Licence | How it is used |
|-------|-----------|---------|----------------|
| Monaco Editor | https://microsoft.github.io/monaco-editor/ | MIT | Loaded via jsDelivr CDN in `app/templates/student/exam_workspace.html` |
| Pyodide | https://pyodide.org/ | MPL-2.0 | Loaded from jsDelivr to run Python in the browser |

## Self-hosted services

| Service | Home page | Licence | How it is used |
|---------|-----------|---------|----------------|
| Judge0 | https://judge0.com/ | GPL-3.0 | Runs student code. It is a separate, unmodified program that we call over HTTP, and its source isn't included in this repository |

## Project licence

CodeExam itself is under the MIT Licence. See [LICENSE](LICENSE).
