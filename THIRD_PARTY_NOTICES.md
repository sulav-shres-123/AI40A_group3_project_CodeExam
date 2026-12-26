# Third-party notices and attributions

CodeExam uses the following third-party software and services. Each item is listed
with its project home (where one exists) and its licence. Licence texts are copied
from the upstream project and are not included here; consult each project's own
LICENCE file for the full terms.

This notice is provided in good faith. If any attribution or licence is missing or
incorrect, please open an issue so it can be corrected.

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
| Pillow | https://python-pillow.org/ | HPND (Pillow licence) |
| PyMySQL | https://github.com/PyMySQL/PyMySQL | MIT |
| python-dotenv | https://github.com/theskumar/python-dotenv | BSD-3-Clause |
| requests | https://requests.readthedocs.io/ | Apache-2.0 |
| Werkzeug | https://palletsprojects.com/p/werkzeug/ | BSD-3-Clause |
| WTForms | https://wtforms.readthedocs.io/ | BSD-3-Clause |
| cryptography | https://cryptography.io/ | Apache-2.0 / BSD-3-Clause (dual) |

> Verify each licence against the package's own LICENCE file (or `licence` metadata
> in the installed distribution) before shipping.

## Frontend assets

| Asset | Home page | Licence | How it is used |
|-------|-----------|---------|----------------|
| Monaco Editor | https://microsoft.github.io/monaco-editor/ | MIT | Loaded via jsDelivr CDN in `app/templates/student/exam_workspace.html` |
| Google Fonts | https://fonts.google.com/ | SIL Open Font Licence 1.1 | Loaded via `app/templates/landing.html` |

## Self-hosted services

| Service | Home page | Licence | How it is used |
|---------|-----------|---------|----------------|
| Judge0 | https://judge0.com/ | GPL-3.0-or-later | Self-hosted sandboxed code execution (`judge0/`). Because CodeExam runs Judge0 source, Judge0's copyleft (GPLv3) obligations apply to the combined work if Judge0 is distributed or modified. |

## Project licence

CodeExam itself is licensed under the MIT Licence — see `LICENSE`.
