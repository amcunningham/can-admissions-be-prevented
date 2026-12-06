# Can emergency admissions of older people be prevented?

What studies of why they happen show. An evidence review by Anne Marie Cunningham, 4 December 2026, with a short film.

Site: https://amcunningham.github.io/can-admissions-be-prevented/

## What is here

- `docs/` is the site that GitHub Pages serves: `index.html` (the film, the summary, the full review, its tables and references), `film.mp4` (3 min 50 s) and `poster.jpg`.
- `review.md` is the same review as Markdown.
- `build/` makes both from `build/review.xml`, an export of the working copy of the review. Run `python3 build/build.py`.

The working copy links a study where it is first cited. The build adds a link to every other mention of a study, using the links the review already has and its reference list. `build/extra_links.json` holds the few addresses the review does not supply, and the studies it mentions by name, such as PRISMATIC.

## How it was made

The working copy of the review is edited elsewhere and exported here. Two AI models, Claude (Anthropic) and ChatGPT (OpenAI), were used to find studies, summarise them and draft the review. I have not read every included study in full. Over more than 100 revisions I read the papers behind key findings, questioned the summaries and conclusions, and had them checked against the sources and corrected. The question, the choice of what to include and the conclusions are mine. The film was made with Claude, working from the review. All the images in it are generated, none shows a real person, place or record, and the sound is synthesised.

The review's methods and limitations are set out in its "Question and methods" section.

## Declaration

I have chaired the independent steering committee of PRISMATIC 2, the study that follows the Welsh trial described in the review. I was not involved in the original trial.

I am a GP. I also work part-time for the Royal College of General Practitioners and for the Department of Health in Northern Ireland. I write here in a personal capacity.
