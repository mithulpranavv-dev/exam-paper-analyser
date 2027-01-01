# Exam Paper Analyser

Upload a syllabus and previous question papers. Get topics ranked for revision, the past questions behind each rank, quizzes and a day-by-day study plan.

This is **topic prioritisation**. It does not predict exam questions. Cover the whole syllabus.

![Today view](results/desktop-today.png)

| Heatmap on a phone | Backtest on a phone |
| --- | --- |
| ![Heatmap](results/phone-heatmap.png) | ![Backtest](results/phone-backtest.png) |

| Light theme on a computer | Light theme on a phone |
|---|---|
| ![Light theme](results/desktop-light-today.png) | ![Light theme on a phone](results/phone-light-heatmap.png) |

The app has a dark and a light theme. It starts with your device setting, and the button at the top switches it. The choice is remembered in that browser.

## Features

- Reads text PDFs, scanned PDFs, photos (JPG, PNG, HEIC) and text files
- Extracts question, year, marks and unit, and flags bad reads for you to fix
- Matches questions to syllabus topics (word and character TF-IDF)
- Topic-by-year heatmap, ranked list, quiz and study plan
- Backtest that hides one year and compares a model with frequency counting
- Read-only share mode and anonymous feedback
- Any number of subjects, many years uploaded at once, and removal of a year or subject
- Search and filter past questions, and download them as CSV
- Insights: marks by unit and questions asked in more than one year
- Progress bars, a focus timer and study plan export to a calendar file
- Custom cursor and motion for mouse users, turned off when reduced motion is set
- AI answers for past questions, built from your notes, with maths and diagram help
- Unit-wise multiple choice quiz
- Missed questions return after 1 day and again 3 days later
- Flashcards from short questions, and a timed mock exam using the latest paper's mark pattern
- Ask a doubt: answered from your notes, or from the model's general knowledge (labelled) when the notes do not cover it
- Edit and mark answers as checked, and print a unit revision sheet
- One planner across all subjects' exam dates
- Runs on your Mac, or online with a private space for each visitor. No API key
- Share tab: one link that opens animated study cards with exam dates, portions and studied topics.

![Study card on a phone](results/phone-study-card.png)

## Setup (macOS)

```bash
brew install python@3.12 tesseract
cd "/Users/pranav/Project And Presentation/2nd Year Projects/exam-paper-analyser"
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m app.cli sample
python -m app.cli serve
```

Open http://127.0.0.1:8000. Stop with Control+C.

## First start

The site opens with five steps: subject, syllabus, question papers, notes (optional) and exam date. Once one subject has topics and questions, it opens straight to **Today**. **+ New subject** runs the steps again. Classmates in share mode skip them.

This is a guided start, not a login or security lock.

## Add your own papers

Press **+ New subject**, then upload from **Add papers**. Or put files here and run the read command:

```
data/private/<subject>/syllabus.pdf
data/private/<subject>/papers/2023.pdf
data/private/<subject>/papers/2024_01.jpg
data/private/<subject>/papers/2024_02.jpg
```

Use small letters, numbers and hyphens for `<subject>`. File names start with the year.

```bash
python -m app.cli read operating-systems
```

Then open **Check reads**. `read --force` reads everything again and discards your fixes. Uploading a year again also discards the fixes for that year.

In the syllabus, each unit starts with a line such as `Unit 1: Title`. Topics are split at commas, semicolons and dashes.

## AI answers and MCQ quiz

1. Install the Ollama app from https://ollama.com/download and open it.
2. Run `ollama pull llama3.2:3b` (2.0 GB). If your Mac has 16 GB of memory or more, `ollama pull qwen2.5:7b` (4.7 GB) is used instead when installed. `EXAM_MODEL` picks another.
3. In **Add papers**, upload your notes.
4. Press **Show answer** under any past question, or open **Quiz** and pick a unit.

Without the model the quiz falls back to self rating. Flashcards, mock exam, planner, revision sheet and your own typed answers work without it.

**Practice** holds the quiz, missed questions, flashcards and mock exam. Missed questions, exam dates and progress are saved in your browser only. The mock exam copies mark values from your latest paper, not its choice rules, and you mark it yourself.

- **Not tested with a real model.** The app side was tested with a stand-in that returns fixed text. Answer and question quality are unknown.
- AI answers and MCQs can be wrong. Check them with your notes or teacher.
- Maths: only plain arithmetic lines are rechecked. That does not show the method is right. Algebra and calculus are not checked.
- Diagrams: the app shows matching pages from your notes and draws simple box-and-arrow flows. It cannot draw circuits, trees or graphs properly.
- Notes are matched by shared words, so the wrong page can be picked.
- In share mode, classmates can see pages of your notes. Share only notes you have the right to share. Their answer requests use your Mac.

## Let classmates try it

```bash
python -m app.cli share
```

Send them the address it prints. They must be on the same Wi-Fi, and your Mac must stay awake. Some college networks block this; a phone hotspot may work. They can view, quiz and send feedback, but cannot upload or edit. They see your subjects, questions and exam dates. Open the app once with `serve` before `share`, so dates you saved earlier are copied for them. The sample is hidden from them when you have a real subject. They can see the question text of every subject you added. Read feedback with:

```bash
python -m app.cli feedback
```

Feedback stores the date, a rating, a yes/partly/no answer and a comment. Emails and long numbers are removed from comments. No names or IP addresses are saved. Quiz ratings and the exam date stay in each person's browser.

## Share your study card

The **Share** tab makes one link with your exam dates, syllabus portions and the topics you ticked as studied. Whoever opens it sees animated cards. No question text is in the link. The details travel inside the link itself (after the `#`), so the server does not store them. Anyone who has the link can see them. Links work from anywhere once the site is online. A link made on your own Mac opens only on your Mac, unless you fill in "Card page address" (GitHub Pages serving the `docs/` folder).

## Put it online with Azure (with AI and sign-in)

Anyone can use the site. Google or Microsoft sign-in is needed only for AI. Each signed-in person gets 30 AI requests a day and the whole site 300. These counts are kept in memory and start again when the app restarts, so also set a budget alert in Azure. The free Gemini tier has its own limits, shown in AI Studio, which may be lower.

To use an Azure OpenAI model instead, set `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_KEY` and `AZURE_OPENAI_DEPLOYMENT` and leave out `GEMINI_API_KEY`. `GEMINI_MODEL` changes the Gemini model.

### 1. AI key

Azure for Students could not run a model here, so the AI uses Google's Gemini API. Sign in at https://aistudio.google.com, create an API key, and keep it private. Never put it in the code or on GitHub.

Gemini's terms allow AI only for users aged 18 or older, and the free tier may not be offered to users in the EEA, Switzerland or the UK. On the free tier Google may use what is sent and people may read it. The site shows this and asks for an "I am 18 or older" tick. The tick cannot check anyone's age. Read https://ai.google.dev/gemini-api/terms before sharing the site.

### 2. Image

Push this folder to the public repository `mithulpranavv-dev/exam-paper-analyser` (commands are under "Put it online" below, steps 1 and 2). GitHub builds the image by itself; watch the Actions tab until it is green. Then open the package from your GitHub profile, Packages, Package settings, and change its visibility to public.

If the push is refused because of the `workflow` scope, the token Git is using is not allowed to add workflow files.

### 3. Create the app

```bash
brew install azure-cli
az login
az extension add --name containerapp --upgrade
az provider register --namespace Microsoft.App --wait
az provider register --namespace Microsoft.OperationalInsights --wait
az group create --name exam-rg --location eastasia
az containerapp env create --name exam-env --resource-group exam-rg --location eastasia --environment-mode WorkloadProfiles
```

If your subscription blocks `eastasia`, use a region it allows. Then run these. The second line waits while you paste the key and press Return. Nothing shows as you paste.

```bash
read -s AIKEY
az containerapp create --name exam-analyser --resource-group exam-rg --environment exam-env \
  --image ghcr.io/mithulpranavv-dev/exam-paper-analyser:latest \
  --ingress external --target-port 8000 --min-replicas 0 --max-replicas 1 --cpu 0.5 --memory 1.0Gi \
  --secrets aikey="$AIKEY" \
  --env-vars EXAM_AUTH=azure GEMINI_API_KEY=secretref:aikey \
  --query properties.configuration.ingress.fqdn --output tsv
unset AIKEY
```

The last command prints your site's address. Keep `--max-replicas 1`: the app stores files on one machine.

### 4. Sign-in

In the Azure portal open the app, then Authentication. Set it to allow unauthenticated access.

- Microsoft: Add identity provider, Microsoft, new app registration, and allow both organisation and personal accounts. A college account may not be allowed to register apps.
- Google: in Google Cloud Console create an OAuth client of type Web application. Add `https://YOUR-ADDRESS` as an authorised JavaScript origin and `https://YOUR-ADDRESS/.auth/login/google/callback` as a redirect URI. Publish the consent screen. Back in Azure, Add identity provider, Google, and paste the client ID and secret.

Turn on sign-in only through this screen. The app trusts the identity headers Azure adds, so never set `EXAM_AUTH=azure` on another host.

### 5. Budget alert and updates

In the Azure portal open Cost Management, Budgets, and add an alert. To publish a change, push to GitHub, wait for Actions, then run:

```bash
az containerapp update --name exam-analyser --resource-group exam-rg \
  --image ghcr.io/mithulpranavv-dev/exam-paper-analyser:latest --revision-suffix v$(date +%m%d%H%M)
```

## Put it online

Setting `EXAM_PUBLIC=1` (the Dockerfile does this) makes the app safe to open to many people:

- Each browser gets its own private space. No sign up.
- Uploaded files are deleted after reading. Question text is kept up to 48 hours without use.
- The browser keeps a copy and puts it back if the server forgets, which free hosts do when they sleep.
- Limits: 6 subjects, 8 MB per file, 15 pages per PDF, 200 topics and 600 questions per subject, 300 visitors' spaces at once.
- Without Azure sign-in and an AI key set, AI answers, the MCQ quiz and notes are off. Self check, flashcards, mock exam, ranking, backtest and study cards work.

### Steps (Render, free plan)

1. Create an empty public repository named `exam-paper-analyser` on GitHub.
2. In this folder:

```bash
git init
git add .
git commit -m "Exam Paper Analyser"
git branch -M main
git remote add origin https://github.com/mithulpranavv-dev/exam-paper-analyser.git
git push -u origin main
```

3. Sign in at https://render.com with GitHub.
4. Choose New, then Blueprint, pick the repository and apply. `render.yaml` sets everything.
5. Wait for the build, then open the address Render shows.

Later changes go live with `git add . && git commit -m "Update" && git push`.

Visitor feedback appears in Render under Logs, in lines starting with `FEEDBACK`.

### What the free plan means

- The site sleeps after 15 minutes without visitors. The next visit takes about a minute.
- 750 instance hours a month.
- A small processor, so reading scans is slower than on a Mac.
- 512 MB of memory. A test with 6 people uploading large photos together peaked at 435 MB on Linux under that cap.

## How ranking works

- **Frequency counting:** topics ordered by how many past questions they had. Marks break ties.
- **Model:** logistic regression on how often, how recently and with how many marks a topic was asked. It trains only on years before the year it is scored on.
- The model is used only if it covers over 5 points more marks on average, with at least 3 hidden years, and loses none of them. Otherwise counting is used.

## Results

All results come from a **synthetic sample**: a made-up Operating Systems syllabus, 20 topics and 6 years of 15 questions (`app/sample.py`). One year is a clean scanned image and one is a simulated photo. **They say nothing about real exam papers.** Numbers are in `results/evaluation.json`.

| Reading the sample | Correct out of 90 |
| --- | --- |
| Questions found | 90 |
| Marks | 90 |
| Unit (papers print unit headings) | 90 |
| Topic | 76 |
| Topic if unit headings are ignored | 70 |

| Share of hidden paper's marks in the top 8 topics | Model | Counting |
| --- | --- | --- |
| Sample as read by the app (4 hidden years) | 58% | 48% |
| Same papers with the true topic labels | 47% | 46% |
| 50 random synthetic datasets with true labels | 45% | 52% |

**The model is not better than frequency counting.** Its 10-point lead on the sample disappears with correct labels, and on 50 random datasets it is behind. Even the rule above called it better in 3 of those 50.

The first version of the rule accepted a smaller lead with a lost year. I tightened it after seeing that labelling errors could flip the result.

The synthetic generator draws each year from fixed topic weights, which suits counting. Real papers may behave differently.

## Limits

- Not tested on real college papers. Tables, two columns, handwriting, maths, diagrams and non-English text may be read badly.
- The photo and scan in the sample are computer-made, which is easier than real phone photos.
- About 1 in 6 sample topics was wrong, and a wrong topic is not always flagged. Check the labels.
- A few years of papers is very little data.
- The quiz needs the AI model to make multiple choice questions.
- Only the first 40 pages of a PDF are read (15 online).
- No login. Use share mode only on a network you trust. Online, your space is tied to one browser, so another device starts empty.
- Online restore brings back topics, questions, fixes, exam dates and your own answers, not the original files.
- Hosting on Azure and real Google and Microsoft sign-in have not been tried. The AI code was tested only against a stand-in, not a real Gemini or Azure model.
- Every Azure model tried on an Azure for Students account failed or could not be bought.
- Hosted mode has not been tried on Render or Azure. A specially built PDF could still use too much memory and restart the site.
- Not tested on macOS, iPhone or Safari. Built and tested on Linux with Python 3.12 and a phone-sized Chromium window.
- The Dockerfile has not been built.

## Optional: better topic matching

Not tested with the real model. It downloads about 70 MB once.

```bash
pip install fastembed
EXAM_EMBED=1 python -m app.cli serve
```

Run `python -m app.cli read <subject> --force` with `EXAM_EMBED=1` to match again.

## Tests

```bash
python -m pytest
```

`tests/test_leak.py` changes the hidden and later years and checks that predictions do not move.

## Docker

```bash
docker build -t exam-analyser .
docker run -p 127.0.0.1:8000:8000 exam-analyser
```

## Rights

Question papers belong to their owners. `data/` and paper file types are in `.gitignore`. Do not commit them.

Font: JetBrains Mono, licence in `app/static/fonts`.
