# ScholarPath AI: Manual Usability Test Plan

This plan covers the usability requirement in the proposal (section 2.2): *users shall be able to create a profile, review recommendations, inspect evidence, save an opportunity, and manage alerts through a clear browser interface.*

Fill in the results tables **only with real sessions**. Use synthetic test profiles or volunteers who have given consent. Do not record personal data.

## Setup

- Build / commit tested: `__________`
- Date(s): `__________`
- Browser and device: `__________`
- Facilitator: `__________`
- Participants: `__` (IDs P1, P2, … only, no names)

Before each session, start from a fresh account. Give the participant a short synthetic profile card, for example: *BSc in Software Engineering, CGPA 3.55, IELTS 7.0, interested in NLP and healthcare AI, wants a fully funded PhD in Germany or the Netherlands*.

## Tasks

| ID | Task given to the participant | Success when | Covers |
|---|---|---|---|
| T1 | Create an account and log in. | The dashboard is shown. | FR-01 |
| T2 | Fill in your academic profile from the profile card. | The profile is saved without errors. | FR-02 |
| T3 | Find fully funded PhD positions in Germany. | A filtered list is shown. | FR-04 |
| T4 | Open your matches and say why the top result was recommended. | The participant names a reason shown on screen. | FR-05, FR-06 |
| T5 | Open one PhD opportunity and say which requirements you meet and which are unclear. | The participant reads the statuses correctly. | FR-08, FR-09 |
| T6 | Find the official source and the last-checked date for that opportunity. | The participant points to both. | FR-14, FR-15 |
| T7 | Say how well your research interests fit the PhD project. | The participant uses the research-fit panel. | FR-10 |
| T8 | Save the opportunity and set its status to "preparing" with a note. | The item appears in the tracker with that status. | FR-11 |
| T9 | Switch on a weekly email digest for changes on saved opportunities, then turn tracking off for one saved item. | Both choices are saved. | FR-11, FR-13 |
| T10 | Switch to night mode and log out. | Both work. | Usability |

## Results per participant

Record **S** (success without help), **H** (success with a hint) or **F** (failed or gave up), plus the time in seconds.

| Task | P1 | P2 | P3 | P4 | P5 |
|---|---|---|---|---|---|
| T1 | | | | | |
| T2 | | | | | |
| T3 | | | | | |
| T4 | | | | | |
| T5 | | | | | |
| T6 | | | | | |
| T7 | | | | | |
| T8 | | | | | |
| T9 | | | | | |
| T10 | | | | | |

## After the session: System Usability Scale (SUS)

Each participant rates the statements from 1 (strongly disagree) to 5 (strongly agree):

1. I think that I would like to use this system frequently.
2. I found the system unnecessarily complex.
3. I thought the system was easy to use.
4. I think that I would need the support of a technical person to be able to use this system.
5. I found the various functions in this system were well integrated.
6. I thought there was too much inconsistency in this system.
7. I would imagine that most people would learn to use this system very quickly.
8. I found the system very cumbersome to use.
9. I felt very confident using the system.
10. I needed to learn a lot of things before I could get going with this system.

**SUS score:** for odd-numbered items use (score − 1). For even-numbered items use (5 − score). Add the ten values and multiply by 2.5. The result is between 0 and 100. Around 68 is usually considered average.

| Participant | SUS score |
|---|---|
| P1 | |
| P2 | |
| P3 | |
| P4 | |
| P5 | |
| **Mean** | |

## Issues found

| # | Task | What happened | Severity (high / medium / low) | Fix / decision |
|---|---|---|---|---|
| 1 | | | | |

## Summary

- Task success rate: `__ / __`
- Mean SUS: `__`
- Main problems and planned fixes: `__________`
