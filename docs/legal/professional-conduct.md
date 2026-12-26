# Professional conduct

We follow the [ACM Code of Ethics and Professional Conduct](https://www.acm.org/code-of-ethics) (2018), together with
the [BCS Code of Conduct](https://www.bcs.org/membership-and-registrations/become-a-member/bcs-code-of-conduct/).
This page shows how the ACM principles affected our decisions.

| ACM principle | What it meant in CodeExam |
|---|---|
| **1.1** Contribute to society and to human well-being | Partial credit, so one failed test doesn't cost a student the whole question |
| **1.2** Avoid harm | No webcam monitoring. A fault in our system never gives a student a 0 |
| **1.3** Be honest and trustworthy | We publish our limits and measured results, and make no claim of certification |
| **1.4** Be fair and take action not to discriminate | Extra time for students who need it. Every student in an exam gets the same tests |
| **1.5** Respect the work required to produce new ideas, inventions, creative works, and computing artifacts | [Third-party notices](../../THIRD_PARTY_NOTICES.md) and [references](references.md) credit the work we use |
| **1.6** Respect privacy | A [data inventory](data-inventory.md) and a privacy notice. Hints are sent without a name or email |
| **1.7** Honor confidentiality | Only a student's teacher and admins can see their exam code and events |
| **2.1** Strive to achieve high quality in both the processes and products of professional work | [Automated tests](../testing.md) for each important rule |
| **2.2** Maintain high standards of professional competence, conduct, and ethical practice | We measured our queries and load, and corrected the design where the results were poor |
| **2.4** Accept and provide appropriate professional review | Changes reach `dev` through a pull request |
| **2.5** Give comprehensive and thorough evaluations of computer systems and their impacts, including analysis of possible risks | An [impact assessment](impact-assessment.md) and a [threat table](../computer-architecture.md#7-threats-and-defences) |
| **2.9** Design and implement systems that are robustly and usably secure | Student code runs in a sandbox with no network. Roles are checked on the server |
| **3.1** Ensure that the public good is the central concern during all professional computing work | A person makes every decision that affects a student |

## How the team works

- Secrets stay in `.env`, which is never committed.
- We collect only the data an exam needs.
- Documentation describes what the system does now. Plans and gaps are labelled as such.

The rules for changing the code are in [CONTRIBUTING.md](../../CONTRIBUTING.md).
